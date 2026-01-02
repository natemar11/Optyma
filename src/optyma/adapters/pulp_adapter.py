import pulp as pl
import uuid
import time
import warnings
from typing import Dict, Any, List, Optional

# Import your core base classes (assuming you kept your AbstractAdapter)
from ..core.base import AbstractAdapter
from ..core.types import OptymaResult, SolverStatus, VariableInfo, VarType as TypesVarType

# Import the NEW Pydantic IR schema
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

class PulpAdapter(AbstractAdapter):
    def __init__(self, model: pl.LpProblem):
        self.model = model
        # Store relaxed constraints for the IIS debugger later
        self._relaxed_constraints: Dict[str, pl.LpConstraint] = {}
        
        # Cache for ID mapping: PuLP Name -> UUID
        self._id_map: Dict[str, str] = {}

    def get_ir(self) -> OptymaModel:
        """
        Converts the raw PuLP model into the Optyma Internal Representation.
        This is the method the Linter will call.
        """
        # 1. Extract Variables
        ir_vars = self._extract_variables()
        
        # 2. Extract Constraints
        ir_cons = self._extract_constraints(ir_vars)
        
        # 3. Extract Objective
        ir_obj = self._extract_objective(ir_vars)

        # 4. Build objective coefficients lookup
        obj_coeffs = {}
        if self.model.objective is not None:
            for var, coeff in self.model.objective.items():
                if var.name in ir_vars:
                    obj_coeffs[var.name] = float(coeff)

        return OptymaModel(
            name=self.model.name,
            variables=ir_vars,
            constraints=ir_cons,
            objective=ir_obj,
            obj_coeffs=obj_coeffs,
            stats={
                "solver_library": "pulp",
                "original_sense": self.model.sense
            }
        )

    def _extract_variables(self) -> Dict[str, Variable]:
        ir_vars = {}
        
        # PuLP variables can be accessed via model.variables()
        for v in self.model.variables():
            # Generate a stable UUID for this run
            v_id = str(uuid.uuid4())
            self._id_map[v.name] = v_id
            
            # Check for Source Info (from our Monkey Patch)
            source_info = getattr(v, "_optyma_source", None)
            ir_source = SourceInfo(**source_info) if source_info else None

            # Map Types
            # Note: PuLP binary variables have cat="Integer" but isBinary() returns True
            v_type = VarType.CONTINUOUS
            if v.isBinary():
                v_type = VarType.BINARY
            elif v.isInteger():
                v_type = VarType.INTEGER

            # Map Bounds (handle None as inf)
            lb = float("-inf") if v.lowBound is None else float(v.lowBound)
            ub = float("inf") if v.upBound is None else float(v.upBound)

            # Validate bounds
            if lb > ub:
                warnings.warn(
                    f"Variable '{v.name}' has invalid bounds: lb={lb} > ub={ub}. "
                    f"This may cause solver infeasibility.",
                    UserWarning
                )

            # Check for initial value (MIP start)
            # In PuLP, varValue can be set before solve as a hint
            initial_val = None
            if v.varValue is not None:
                initial_val = float(v.varValue)

            # Create IR Object
            ir_v = Variable(
                id=v_id,
                name=v.name,
                # For PuLP, group_name is just the name usually,
                # unless we parse underscores later.
                group_name=v.name,
                var_type=v_type,
                lb=lb,
                ub=ub,
                initial_value=initial_val,
                source=ir_source
            )
            ir_vars[v.name] = ir_v
            
        return ir_vars

    def _extract_constraints(self, ir_vars: Dict[str, Variable]) -> Dict[str, Constraint]:
        ir_cons = {}
        
        # Iterate over {name: LpConstraint}
        for name, c in self.model.constraints.items():
            
            # 1. Build Body (Linear Expression)
            terms = []
            for var, coeff in c.items():
                if var.name in ir_vars:
                    terms.append(LinearTerm(
                        var_id=ir_vars[var.name].id,
                        coefficient=float(coeff)
                    ))
                else:
                    warnings.warn(
                        f"Constraint '{name}' references variable '{var.name}' "
                        f"which was not found in extracted variables. Skipping term.",
                        UserWarning
                    )
            
            # 2. Map Sense
            # PuLP senses: -1 (LE), 0 (EQ), 1 (GE)
            sense = ConstraintSense.EQ
            if c.sense == -1: 
                sense = ConstraintSense.LE
            elif c.sense == 1: 
                sense = ConstraintSense.GE

            # 3. Handle RHS
            # PuLP stores constraints as "Expression + constant op 0"
            # So "3x <= 10" is stored as "3x - 10 <= 0"
            # We want to convert back to "Body op RHS", so RHS = -constant
            rhs = -float(c.constant) if c.constant is not None else 0.0

            # 4. Source Info (if we patch LpConstraint later)
            source_info = getattr(c, "_optyma_source", None)
            ir_source = SourceInfo(**source_info) if source_info else None

            ir_c = Constraint(
                id=str(uuid.uuid4()),
                name=name,
                indices=[],  # PuLP doesn't have indexed constraints
                body=LinearExpression(terms=terms, offset=0.0),
                sense=sense,
                rhs=rhs,
                source=ir_source
            )
            ir_cons[name] = ir_c
            
        return ir_cons

    def _extract_objective(self, ir_vars: Dict[str, Variable]) -> Optional[Objective]:
        if self.model.objective is None:
            return None

        # PuLP Objective is just an LpAffineExpression
        obj_expr = self.model.objective
        
        terms = []
        for var, coeff in obj_expr.items():
            if var.name in ir_vars:
                terms.append(LinearTerm(
                    var_id=ir_vars[var.name].id,
                    coefficient=float(coeff)
                ))
            else:
                warnings.warn(
                    f"Objective references variable '{var.name}' "
                    f"which was not found in extracted variables. Skipping term.",
                    UserWarning
                )

        # PuLP Sense: 1 (Min), -1 (Max)
        sense = Sense.MIN
        if self.model.sense == -1:
            sense = Sense.MAX

        return Objective(
            expression=LinearExpression(
                terms=terms, 
                offset=float(obj_expr.constant) if obj_expr.constant else 0.0
            ),
            sense=sense
        )

    # --- DEBUGGING / IIS UTILITIES (Preserved from your code) ---

    def relax_constraint(self, name: str) -> None:
        """
        Temporarily removes a constraint from the model. 
        Used by the IIS Deletion Filter.
        """
        if name in self.model.constraints:
            self._relaxed_constraints[name] = self.model.constraints[name]
            del self.model.constraints[name]

    def restore_constraint(self, name: str) -> None:
        """
        Restores a previously relaxed constraint.
        """
        if name in self._relaxed_constraints:
            self.model.constraints[name] = self._relaxed_constraints[name]
            del self._relaxed_constraints[name]

    def get_constraints(self) -> Dict[str, Any]:
        """Return a dictionary of {name: constraint_obj}"""
        return dict(self.model.constraints)

    def get_model_name(self) -> str:
        """Returns the name of the model"""
        return self.model.name

    def get_constraint_coeffs(self, name: str) -> Dict[str, float]:
        """Return the linear coefficients of a specific constraint"""
        if name not in self.model.constraints:
            return {}
        constraint = self.model.constraints[name]
        return {var.name: float(coeff) for var, coeff in constraint.items()}

    def get_variables(self) -> List[VariableInfo]:
        """Returns a list of variables with their bounds and types"""
        result = []
        for v in self.model.variables():
            cat = TypesVarType.CONTINUOUS
            if v.cat == pl.LpInteger:
                cat = TypesVarType.INTEGER
            elif v.cat == pl.LpBinary:
                cat = TypesVarType.BINARY
            result.append(VariableInfo(
                name=v.name,
                low_bound=v.lowBound if v.lowBound is not None else float("-inf"),
                up_bound=v.upBound if v.upBound is not None else float("inf"),
                cat=cat
            ))
        return result

    def solve(self) -> OptymaResult:
        """
        Runs the solver (CBC default). 
        Useful for the 'Debug' command, not needed for 'Check'.
        """
        start_time = time.time()
        
        # Suppress output for clean CLI experience
        status_code = self.model.solve(pl.PULP_CBC_CMD(msg=False))
        duration = time.time() - start_time

        status_map = {
            pl.LpStatusOptimal: SolverStatus.OPTIMAL,
            pl.LpStatusInfeasible: SolverStatus.INFEASIBLE,
            pl.LpStatusUnbounded: SolverStatus.UNBOUNDED,
            pl.LpStatusUndefined: SolverStatus.UNDEFINED,
            pl.LpStatusNotSolved: SolverStatus.ERROR
        }
        final_status = status_map.get(status_code, SolverStatus.UNDEFINED)

        obj_val = None
        if final_status in [SolverStatus.OPTIMAL, SolverStatus.FEASIBLE]:
            obj_val = pl.value(self.model.objective)

        return OptymaResult(
            status=final_status,
            obj_value=obj_val,
            solve_time=duration,
            solver_name="PuLP-CBC"
        )