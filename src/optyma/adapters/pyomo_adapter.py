import uuid
import time
from typing import Dict, Any, List, Optional, Union

# Pyomo Imports
try:
    import pyomo.environ as pyo
    from pyomo.repn import generate_standard_repn
except ImportError:
    pass # Handled by the lazy loader in main.py

# Optyma Core
from ..core.base import AbstractAdapter
from ..core.types import OptymaResult, SolverStatus
from ..core.ir import (
    OptymaModel, 
    Variable, 
    Constraint, 
    Objective,
    LinearExpression, 
    LinearTerm, 
    VarType, 
    Sense, 
    ConstraintSense, 
    SourceInfo
)


#TODO: Update adapter for all abstract methods
class PyomoAdapter(AbstractAdapter):
    def __init__(self, model):
        # Type hint is effectively pyo.Model or pyo.Block
        self.model = model
        
        # In Pyomo, we don't need to delete constraints to relax them.
        # We can just use .deactivate(). We track them here to know what to restore.
        self._deactivated_constraints: List[Any] = []
        
        # Cache for ID mapping: id(PyomoVarData) -> UUID
        # We use python's id() because Pyomo objects are hashable and unique
        self._id_map: Dict[int, str] = {}

    def get_ir(self) -> OptymaModel:
        """
        Converts Pyomo Model -> Optyma IR.
        Uses 'generate_standard_repn' to extract linear coefficients reliably.
        """
        # 1. Extract Variables
        ir_vars = self._extract_variables()
        
        # 2. Extract Constraints
        ir_cons = self._extract_constraints(ir_vars)
        
        # 3. Extract Objective
        ir_obj = self._extract_objective(ir_vars)

        return OptymaModel(
            name=self.model.name or "PyomoModel",
            variables=ir_vars,
            constraints=ir_cons,
            objective=ir_obj,
            stats={
                "solver_library": "pyomo"
            }
        )

    def _extract_variables(self) -> Dict[str, Variable]:
        ir_vars = {}
        
        # Iterate over all Variable containers (e.g., model.x, model.y)
        for var_component in self.model.component_objects(pyo.Var, active=True):
            
            # Check for Source Info on the CONTAINER (model.x), not the element (model.x[1])
            # This comes from our monkey patch on Var.__init__
            source_info = getattr(var_component, "_optyma_source", None)
            ir_source = SourceInfo(**source_info) if source_info else None
            
            # Now iterate over the actual indices (scalar vars loop once with index=None)
            for index, var_data in var_component.items():
                # Generate internal ID
                v_id = str(uuid.uuid4())
                self._id_map[id(var_data)] = v_id
                
                # Determine Name and Group
                # name="x[1]", group_name="x", indices=[1]
                full_name = var_data.name
                group_name = var_component.name
                indices = [index] if index is not None else []
                # Handle multi-dimensional indices (1, 'A') -> [1, 'A']
                if isinstance(index, tuple):
                    indices = list(index)

                # Map Type
                v_type = VarType.CONTINUOUS
                if var_data.is_integer():
                    v_type = VarType.INTEGER
                elif var_data.is_binary():
                    v_type = VarType.BINARY

                # Map Bounds
                lb = float("-inf") if var_data.lb is None else float(var_data.lb)
                ub = float("inf") if var_data.ub is None else float(var_data.ub)

                ir_v = Variable(
                    id=v_id,
                    name=full_name,
                    group_name=group_name,
                    indices=indices, # Supports hierarchy!
                    var_type=v_type,
                    lb=lb,
                    ub=ub,
                    source=ir_source
                )
                ir_vars[full_name] = ir_v
                
        return ir_vars

    def _extract_constraints(self, ir_vars: Dict[str, Variable]) -> Dict[str, Constraint]:
        ir_cons = {}
        
        for con_component in self.model.component_objects(pyo.Constraint, active=True):
            
            # Source info is on the container
            source_info = getattr(con_component, "_optyma_source", None)
            ir_source = SourceInfo(**source_info) if source_info else None

            for index, con_data in con_component.items():
                if not con_data.active:
                    continue

                # Use Pyomo's REPN system to get linear coefficients (Ax + b)
                # This handles complex expressions like 2*(3*x + 5) automatically
                repn = generate_standard_repn(con_data.body)
                
                if not repn.is_linear():
                    # For Phase 0, we warn/skip nonlinear constraints or treat as opaque
                    # In future, add NonLinearExpression to IR
                    continue 

                terms = []
                # repn.linear_vars is a list of var objects
                # repn.linear_coefs is a list of floats
                for var, coeff in zip(repn.linear_vars, repn.linear_coefs):
                    # Find our IR ID for this variable
                    if id(var) in self._id_map:
                        terms.append(LinearTerm(
                            variable_id=self._id_map[id(var)],
                            coefficient=float(coeff)
                        ))
                
                # Handle Constant offset in body
                offset = float(repn.constant) if repn.constant else 0.0

                # Determine Sense and RHS
                # Pyomo constraints can be Equality (==), Inequality (<= or >=), or Range (lb <= body <= ub)
                # We normalize to Body Sense RHS
                
                body = LinearExpression(terms=terms, offset=offset)
                
                # Equality
                if con_data.equality:
                    ir_c = Constraint(
                        id=str(uuid.uuid4()),
                        name=con_data.name,
                        group_name=con_component.name,
                        indices=[index] if index is not None else [],
                        body=body,
                        sense=ConstraintSense.EQ,
                        rhs=float(con_data.lower), # lower == upper for equality
                        source=ir_source
                    )
                    ir_cons[con_data.name] = ir_c

                # Inequality (<= or >= or Range)
                else:
                    # If has Upper Bound (Body <= UB)
                    if con_data.has_ub():
                        ir_c = Constraint(
                            id=str(uuid.uuid4()),
                            name=con_data.name, # If range, might need suffix
                            group_name=con_component.name,
                            indices=[index] if index is not None else [],
                            body=body,
                            sense=ConstraintSense.LE,
                            rhs=float(con_data.upper),
                            source=ir_source
                        )
                        ir_cons[con_data.name] = ir_c
                    
                    # If has Lower Bound (Body >= LB)
                    # Note: Range constraints (LB <= Body <= UB) will generate TWO constraints in Optyma
                    if con_data.has_lb():
                        # Append suffix for uniqueness if it was a range constraint
                        name_suffix = "_lb" if con_data.has_ub() else ""
                        ir_c = Constraint(
                            id=str(uuid.uuid4()),
                            name=con_data.name + name_suffix,
                            group_name=con_component.name,
                            indices=[index] if index is not None else [],
                            body=body,
                            sense=ConstraintSense.GE,
                            rhs=float(con_data.lower),
                            source=ir_source
                        )
                        ir_cons[con_data.name + name_suffix] = ir_c

        return ir_cons

    def _extract_objective(self, ir_vars: Dict[str, Variable]) -> Optional[Objective]:
        # Get first active objective
        objs = list(self.model.component_data_objects(pyo.Objective, active=True))
        if not objs:
            return None
        
        obj_data = objs[0] # Assume single objective for now
        
        repn = generate_standard_repn(obj_data.expr)
        terms = []
        for var, coeff in zip(repn.linear_vars, repn.linear_coefs):
            if id(var) in self._id_map:
                terms.append(LinearTerm(
                    variable_id=self._id_map[id(var)],
                    coefficient=float(coeff)
                ))
        
        sense = Sense.MIN if obj_data.sense == pyo.minimize else Sense.MAX
        
        return Objective(
            expression=LinearExpression(
                terms=terms, 
                offset=float(repn.constant) if repn.constant else 0.0
            ),
            sense=sense
        )

    # --- DEBUGGER METHODS ---

    def relax_constraint(self, name: str) -> None:
        """
        Deactivates a constraint in Pyomo. 
        Much cleaner than PuLP's delete method.
        """
        # We have to find the component by name
        # This is a linear search, can be optimized with a map later
        con = self.model.find_component(name)
        if con and con.active:
            con.deactivate()
            self._deactivated_constraints.append(con)

    def restore_constraint(self, name: str) -> None:
        """
        Restores a deactivated constraint.
        """
        # Find it in our list and reactivate
        # (Simplified logic: assumes name matches exactly)
        con = self.model.find_component(name)
        if con and con in self._deactivated_constraints:
            con.activate()
            self._deactivated_constraints.remove(con)

    def solve(self) -> OptymaResult:
        """
        Runs Pyomo solver interface.
        """
        start_time = time.time()
        
        # Select solver (defaulting to cbc or glpk, customizable later)
        solver = pyo.SolverFactory('cbc') 
        
        if not solver.available():
             # Fallback or error
             return OptymaResult(status=SolverStatus.ERROR, solve_time=0.0)

        results = solver.solve(self.model)
        duration = time.time() - start_time
        
        # Map Pyomo Status
        status = results.solver.status
        termination = results.solver.termination_condition
        
        final_status = SolverStatus.UNDEFINED
        if termination == pyo.TerminationCondition.optimal:
            final_status = SolverStatus.OPTIMAL
        elif termination == pyo.TerminationCondition.infeasible:
            final_status = SolverStatus.INFEASIBLE
        
        obj_val = pyo.value(self.model.objective_expr) if final_status == SolverStatus.OPTIMAL else None

        return OptymaResult(
            status=final_status,
            obj_value=obj_val,
            solve_time=duration,
            solver_name="Pyomo-CBC"
        )