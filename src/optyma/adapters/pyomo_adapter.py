import uuid
import time
import warnings
from typing import Dict, Any, List, Optional, Union

# Pyomo Imports
try:
    import pyomo.environ as pyo
    from pyomo.repn import generate_standard_repn
except ImportError:
    pass  # Handled by the lazy loader in main.py

# Optyma Core
from ..core.base import AbstractAdapter
from ..core.types import OptymaResult, SolverStatus, VariableInfo, VarType as TypesVarType
from ..core.ir import (
    OptymaModel,
    Variable,
    Constraint,
    SOSConstraint,
    Objective,
    LinearExpression,
    LinearTerm,
    VarType,
    Sense,
    ConstraintSense,
    SOSType,
    SourceInfo
)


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

        # 3. Extract SOS Constraints
        ir_sos = self._extract_sos_constraints(ir_vars)

        # 4. Extract Objective
        ir_obj = self._extract_objective(ir_vars)

        # 5. Build objective coefficients lookup
        obj_coeffs = {}
        if ir_obj is not None:
            # Build var_id -> var_name reverse lookup
            id_to_name = {v.id: name for name, v in ir_vars.items()}
            for term in ir_obj.expression.terms:
                if term.var_id in id_to_name:
                    obj_coeffs[id_to_name[term.var_id]] = term.coefficient

        return OptymaModel(
            name=self.model.name or "PyomoModel",
            variables=ir_vars,
            constraints=ir_cons,
            sos_constraints=ir_sos,
            objective=ir_obj,
            obj_coeffs=obj_coeffs,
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
                # Note: is_integer() returns True for binary vars, so check is_binary() first
                v_type = VarType.CONTINUOUS
                if var_data.is_binary():
                    v_type = VarType.BINARY
                elif var_data.is_integer():
                    v_type = VarType.INTEGER

                # Map Bounds
                lb = float("-inf") if var_data.lb is None else float(var_data.lb)
                ub = float("inf") if var_data.ub is None else float(var_data.ub)

                # Validate bounds
                if lb > ub:
                    warnings.warn(
                        f"Variable '{full_name}' has invalid bounds: lb={lb} > ub={ub}. "
                        f"This may cause solver infeasibility.",
                        UserWarning
                    )

                # Check for initial value (MIP start)
                # In Pyomo, var.value can be set before solve as a hint
                initial_val = None
                if var_data.value is not None:
                    initial_val = float(var_data.value)

                ir_v = Variable(
                    id=v_id,
                    name=full_name,
                    group_name=group_name,
                    indices=indices,
                    var_type=v_type,
                    lb=lb,
                    ub=ub,
                    initial_value=initial_val,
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
                    warnings.warn(
                        f"Constraint '{con_data.name}' contains nonlinear terms and will be skipped. "
                        f"Only linear constraints are currently supported.",
                        UserWarning
                    )
                    continue

                terms = []
                # repn.linear_vars is a list of var objects
                # repn.linear_coefs is a list of floats
                for var, coeff in zip(repn.linear_vars, repn.linear_coefs):
                    # Find our IR ID for this variable
                    if id(var) in self._id_map:
                        terms.append(LinearTerm(
                            var_id=self._id_map[id(var)],
                            coefficient=float(coeff)
                        ))
                    else:
                        warnings.warn(
                            f"Constraint '{con_data.name}' references variable '{var.name}' "
                            f"which was not found in extracted variables. Skipping term.",
                            UserWarning
                        )
                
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
                    # Check for Range constraint (LB <= Body <= UB)
                    if con_data.has_lb() and con_data.has_ub():
                        ir_c = Constraint(
                            id=str(uuid.uuid4()),
                            name=con_data.name,
                            group_name=con_component.name,
                            indices=[index] if index is not None else [],
                            body=body,
                            sense=ConstraintSense.RANGE,
                            rhs=float(con_data.upper),
                            rhs_lower=float(con_data.lower),
                            source=ir_source
                        )
                        ir_cons[con_data.name] = ir_c
                    # Upper Bound only (Body <= UB)
                    elif con_data.has_ub():
                        ir_c = Constraint(
                            id=str(uuid.uuid4()),
                            name=con_data.name,
                            group_name=con_component.name,
                            indices=[index] if index is not None else [],
                            body=body,
                            sense=ConstraintSense.LE,
                            rhs=float(con_data.upper),
                            source=ir_source
                        )
                        ir_cons[con_data.name] = ir_c
                    # Lower Bound only (Body >= LB)
                    elif con_data.has_lb():
                        ir_c = Constraint(
                            id=str(uuid.uuid4()),
                            name=con_data.name,
                            group_name=con_component.name,
                            indices=[index] if index is not None else [],
                            body=body,
                            sense=ConstraintSense.GE,
                            rhs=float(con_data.lower),
                            source=ir_source
                        )
                        ir_cons[con_data.name] = ir_c

        return ir_cons

    def _extract_sos_constraints(self, ir_vars: Dict[str, Variable]) -> Dict[str, SOSConstraint]:
        """Extract SOS1 and SOS2 constraints from Pyomo model."""
        ir_sos = {}

        for sos_component in self.model.component_objects(pyo.SOSConstraint, active=True):
            source_info = getattr(sos_component, "_optyma_source", None)
            ir_source = SourceInfo(**source_info) if source_info else None

            for index, sos_data in sos_component.items():
                if not sos_data.active:
                    continue

                # Determine SOS type
                sos_level = sos_data.level
                if sos_level == 1:
                    sos_type = SOSType.SOS1
                elif sos_level == 2:
                    sos_type = SOSType.SOS2
                else:
                    continue  # Unknown SOS type

                # Extract variables and weights
                var_ids = []
                weights = []
                for var, weight in sos_data.get_items():
                    if id(var) in self._id_map:
                        var_ids.append(self._id_map[id(var)])
                        weights.append(float(weight))

                ir_sos_c = SOSConstraint(
                    id=str(uuid.uuid4()),
                    name=sos_data.name if hasattr(sos_data, 'name') else f"{sos_component.name}[{index}]",
                    sos_type=sos_type,
                    var_ids=var_ids,
                    weights=weights,
                    source=ir_source
                )
                ir_sos[ir_sos_c.name] = ir_sos_c

        return ir_sos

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
                    var_id=self._id_map[id(var)],
                    coefficient=float(coeff)
                ))
            else:
                warnings.warn(
                    f"Objective references variable '{var.name}' "
                    f"which was not found in extracted variables. Skipping term.",
                    UserWarning
                )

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

    def get_constraints(self) -> Dict[str, Any]:
        """Return a dictionary of {name: constraint_obj}"""
        result = {}
        for con_data in self.model.component_data_objects(pyo.Constraint, active=True):
            result[con_data.name] = con_data
        return result

    def get_model_name(self) -> str:
        """Returns the name of the model"""
        return self.model.name or "PyomoModel"

    def get_constraint_coeffs(self, name: str) -> Dict[str, float]:
        """Return the linear coefficients of a specific constraint"""
        con = self.model.find_component(name)
        if con is None:
            return {}

        # Handle both indexed and scalar constraints
        if hasattr(con, 'body'):
            # Scalar constraint
            con_data = con
        else:
            # This shouldn't happen with find_component on a full name
            return {}

        repn = generate_standard_repn(con_data.body)
        if not repn.is_linear():
            return {}

        result = {}
        for var, coeff in zip(repn.linear_vars, repn.linear_coefs):
            result[var.name] = float(coeff)
        return result

    def get_variables(self) -> List[VariableInfo]:
        """Returns a list of variables with their bounds and types"""
        result = []
        for var_data in self.model.component_data_objects(pyo.Var, active=True):
            cat = TypesVarType.CONTINUOUS
            if var_data.is_integer():
                cat = TypesVarType.INTEGER
            elif var_data.is_binary():
                cat = TypesVarType.BINARY

            lb = float("-inf") if var_data.lb is None else float(var_data.lb)
            ub = float("inf") if var_data.ub is None else float(var_data.ub)

            result.append(VariableInfo(
                name=var_data.name,
                low_bound=lb,
                up_bound=ub,
                cat=cat
            ))
        return result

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