import uuid
import time
import warnings
from typing import Dict, Any, List, Optional

# Gurobi imports (optional dependency)
try:
    import gurobipy as gp
    from gurobipy import GRB
except ImportError:
    pass  # Handled by lazy loader

# Optyma Core
from ..core.base import AbstractAdapter
from ..core.types import OptymaResult, SolverStatus, VariableInfo, VarType as TypesVarType
from ..core.ir import (
    OptymaModel,
    Variable,
    Constraint,
    SOSConstraint,
    IndicatorConstraint,
    Objective,
    LinearExpression,
    LinearTerm,
    VarType,
    Sense,
    ConstraintSense,
    SOSType,
    SourceInfo
)


class GurobiAdapter(AbstractAdapter):
    def __init__(self, model: "gp.Model"):
        self.model = model
        # Ensure model is updated before reading
        self.model.update()

        # Store removed constraints for relaxation/restoration
        self._relaxed_constraints: Dict[str, Dict[str, Any]] = {}

        # Cache for ID mapping: Gurobi VarName -> UUID
        self._id_map: Dict[str, str] = {}

        # Cache constraint lookup by name
        self._constr_by_name: Dict[str, "gp.Constr"] = {}
        self._build_constr_cache()

    def _build_constr_cache(self) -> None:
        """Build a cache of constraints by name for fast lookup."""
        for c in self.model.getConstrs():
            self._constr_by_name[c.ConstrName] = c

    def get_ir(self) -> OptymaModel:
        """
        Converts the Gurobi model into the Optyma Internal Representation.
        """
        # Ensure model state is current
        self.model.update()

        # 1. Extract Variables
        ir_vars = self._extract_variables()

        # 2. Extract Constraints
        ir_cons = self._extract_constraints(ir_vars)

        # 3. Extract SOS Constraints
        ir_sos = self._extract_sos_constraints(ir_vars)

        # 4. Extract Indicator Constraints
        ir_indicators = self._extract_indicator_constraints(ir_vars)

        # 5. Extract Objective
        ir_obj = self._extract_objective(ir_vars)

        # 6. Build objective coefficients lookup
        # In Gurobi, we can use var.Obj attribute directly
        obj_coeffs = {}
        for v in self.model.getVars():
            coeff = v.Obj
            if coeff != 0.0:
                obj_coeffs[v.VarName] = float(coeff)

        return OptymaModel(
            name=self.model.ModelName,
            variables=ir_vars,
            constraints=ir_cons,
            sos_constraints=ir_sos,
            indicator_constraints=ir_indicators,
            objective=ir_obj,
            obj_coeffs=obj_coeffs,
            stats={
                "solver_library": "gurobi",
                "num_vars": self.model.NumVars,
                "num_constrs": self.model.NumConstrs,
                "num_sos": len(ir_sos),
                "num_indicators": len(ir_indicators),
            }
        )

    def _extract_variables(self) -> Dict[str, Variable]:
        ir_vars = {}

        for v in self.model.getVars():
            # Generate a stable UUID for this run
            v_id = str(uuid.uuid4())
            self._id_map[v.VarName] = v_id

            # Check for Source Info (from monkey patch, if applied)
            source_info = getattr(v, "_optyma_source", None)
            ir_source = SourceInfo(**source_info) if source_info else None

            # Map Variable Types
            v_type = VarType.CONTINUOUS
            if v.VType == GRB.BINARY:
                v_type = VarType.BINARY
            elif v.VType == GRB.INTEGER:
                v_type = VarType.INTEGER
            elif v.VType == GRB.SEMICONT:
                warnings.warn(
                    f"Variable '{v.VarName}' is semi-continuous. "
                    "Mapping to CONTINUOUS (semi-continuous not yet in IR)."
                )
                v_type = VarType.CONTINUOUS
            elif v.VType == GRB.SEMIINT:
                warnings.warn(
                    f"Variable '{v.VarName}' is semi-integer. "
                    "Mapping to INTEGER (semi-integer not yet in IR)."
                )
                v_type = VarType.INTEGER

            # Map Bounds
            lb = v.LB if v.LB > -GRB.INFINITY else float("-inf")
            ub = v.UB if v.UB < GRB.INFINITY else float("inf")

            # Validate bounds
            if lb > ub:
                warnings.warn(
                    f"Variable '{v.VarName}' has invalid bounds: lb={lb} > ub={ub}. "
                    f"This may cause solver infeasibility.",
                    UserWarning
                )

            # Check for initial value (MIP start)
            # In Gurobi, use var.Start for MIP start hints
            initial_val = None
            try:
                start_val = v.Start
                if start_val is not None and start_val != GRB.UNDEFINED:
                    initial_val = float(start_val)
            except Exception:
                pass  # Start value not set or not applicable

            # Create IR Object
            ir_v = Variable(
                id=v_id,
                name=v.VarName,
                group_name=v.VarName,  # Gurobi doesn't have variable groups
                var_type=v_type,
                lb=lb,
                ub=ub,
                initial_value=initial_val,
                source=ir_source
            )
            ir_vars[v.VarName] = ir_v

        return ir_vars

    def _extract_constraints(self, ir_vars: Dict[str, Variable]) -> Dict[str, Constraint]:
        ir_cons = {}

        for c in self.model.getConstrs():
            # Get the linear expression (row) for this constraint
            row = self.model.getRow(c)

            # Build terms
            terms = []
            for i in range(row.size()):
                var = row.getVar(i)
                coeff = row.getCoeff(i)
                if var.VarName in self._id_map:
                    terms.append(LinearTerm(
                        var_id=self._id_map[var.VarName],
                        coefficient=float(coeff)
                    ))
                else:
                    warnings.warn(
                        f"Constraint '{c.ConstrName}' references variable '{var.VarName}' "
                        f"which was not found in extracted variables. Skipping term.",
                        UserWarning
                    )

            # Map Sense
            sense = ConstraintSense.EQ
            if c.Sense == GRB.LESS_EQUAL:
                sense = ConstraintSense.LE
            elif c.Sense == GRB.GREATER_EQUAL:
                sense = ConstraintSense.GE
            elif c.Sense == GRB.EQUAL:
                sense = ConstraintSense.EQ

            # Get RHS
            rhs = float(c.RHS)

            # Source Info (if available)
            source_info = getattr(c, "_optyma_source", None)
            ir_source = SourceInfo(**source_info) if source_info else None

            ir_c = Constraint(
                id=str(uuid.uuid4()),
                name=c.ConstrName,
                indices=[],  # Gurobi doesn't have indexed constraints
                body=LinearExpression(terms=terms, offset=0.0),
                sense=sense,
                rhs=rhs,
                source=ir_source
            )
            ir_cons[c.ConstrName] = ir_c

        return ir_cons

    def _extract_objective(self, ir_vars: Dict[str, Variable]) -> Optional[Objective]:
        obj = self.model.getObjective()

        # Check if objective is quadratic
        if isinstance(obj, gp.QuadExpr):
            warnings.warn(
                "Quadratic objective detected. Only extracting linear terms. "
                "Quadratic terms will be ignored."
            )
            # Extract only linear part
            terms = []
            for i in range(obj.size()):
                var = obj.getVar(i)
                coeff = obj.getCoeff(i)
                if var.VarName in self._id_map:
                    terms.append(LinearTerm(
                        var_id=self._id_map[var.VarName],
                        coefficient=float(coeff)
                    ))
                else:
                    warnings.warn(
                        f"Objective references variable '{var.VarName}' "
                        f"which was not found in extracted variables. Skipping term.",
                        UserWarning
                    )
            offset = float(obj.getConstant()) if hasattr(obj, 'getConstant') else 0.0
        elif isinstance(obj, gp.LinExpr):
            terms = []
            for i in range(obj.size()):
                var = obj.getVar(i)
                coeff = obj.getCoeff(i)
                if var.VarName in self._id_map:
                    terms.append(LinearTerm(
                        var_id=self._id_map[var.VarName],
                        coefficient=float(coeff)
                    ))
                else:
                    warnings.warn(
                        f"Objective references variable '{var.VarName}' "
                        f"which was not found in extracted variables. Skipping term.",
                        UserWarning
                    )
            offset = float(obj.getConstant())
        else:
            # No objective or unknown type
            return None

        # Map sense: Gurobi ModelSense: 1 = minimize, -1 = maximize
        sense = Sense.MIN if self.model.ModelSense == GRB.MINIMIZE else Sense.MAX

        return Objective(
            expression=LinearExpression(terms=terms, offset=offset),
            sense=sense
        )

    def _extract_sos_constraints(self, ir_vars: Dict[str, Variable]) -> Dict[str, SOSConstraint]:
        """Extract SOS1 and SOS2 constraints from Gurobi model.

        Note: Gurobi's Python API for SOS constraints has limited introspection.
        We extract what we can, but some details may not be fully recoverable.
        """
        ir_sos = {}

        try:
            # Check if model has SOS constraints
            num_sos = self.model.NumSOS
            if num_sos == 0:
                return ir_sos

            sos_list = self.model.getSOSs()
        except Exception:
            return ir_sos  # No SOS constraints or not supported

        for i, sos in enumerate(sos_list):
            try:
                # Try different methods to get SOS data
                # Gurobi API varies by version
                var_ids = []
                weights = []

                # Method 1: Try direct attribute access (newer Gurobi versions)
                try:
                    sos_vars = sos.Vars if hasattr(sos, 'Vars') else []
                    sos_weights = sos.Weights if hasattr(sos, 'Weights') else []
                    for var, weight in zip(sos_vars, sos_weights):
                        if var.VarName in self._id_map:
                            var_ids.append(self._id_map[var.VarName])
                            weights.append(float(weight))
                except Exception:
                    pass

                # If we couldn't get any variables, skip this SOS
                if not var_ids:
                    warnings.warn(
                        f"Could not extract SOS constraint {i} details. "
                        "Gurobi SOS introspection may be limited."
                    )
                    continue

                # Default to SOS1 since we can't determine type from API
                sos_type = SOSType.SOS1
                sos_name = f"SOS_{i}"

                ir_sos_c = SOSConstraint(
                    id=str(uuid.uuid4()),
                    name=sos_name,
                    sos_type=sos_type,
                    var_ids=var_ids,
                    weights=weights,
                    source=None
                )
                ir_sos[sos_name] = ir_sos_c
            except Exception as e:
                warnings.warn(f"Failed to extract SOS constraint {i}: {e}")
                continue

        return ir_sos

    def _extract_indicator_constraints(self, ir_vars: Dict[str, Variable]) -> Dict[str, IndicatorConstraint]:
        """Extract indicator constraints from Gurobi model."""
        ir_indicators = {}

        try:
            gen_constrs = self.model.getGenConstrs()
        except Exception:
            return ir_indicators  # No general constraints or not supported

        for gc in gen_constrs:
            # Check if it's an indicator constraint
            if gc.GenConstrType != GRB.GENCONSTR_INDICATOR:
                continue

            gc_name = gc.GenConstrName

            try:
                # Get indicator constraint details
                binvar, binval, expr, sense, rhs = self.model.getGenConstrIndicator(gc)
            except Exception:
                continue

            # Build the implied constraint
            terms = []
            if isinstance(expr, gp.LinExpr):
                for j in range(expr.size()):
                    var = expr.getVar(j)
                    coeff = expr.getCoeff(j)
                    if var.VarName in self._id_map:
                        terms.append(LinearTerm(
                            var_id=self._id_map[var.VarName],
                            coefficient=float(coeff)
                        ))
                offset = float(expr.getConstant())
            else:
                continue  # Not a linear expression

            # Map sense
            con_sense = ConstraintSense.EQ
            if sense == GRB.LESS_EQUAL:
                con_sense = ConstraintSense.LE
            elif sense == GRB.GREATER_EQUAL:
                con_sense = ConstraintSense.GE

            implied_con = Constraint(
                id=str(uuid.uuid4()),
                name=f"{gc_name}_implied",
                indices=[],
                body=LinearExpression(terms=terms, offset=offset),
                sense=con_sense,
                rhs=float(rhs),
                source=None
            )

            # Get binary variable ID
            binary_var_id = self._id_map.get(binvar.VarName)
            if binary_var_id is None:
                continue

            ir_ind = IndicatorConstraint(
                id=str(uuid.uuid4()),
                name=gc_name,
                binary_var_id=binary_var_id,
                active_value=int(binval),
                implied_constraint=implied_con,
                source=None
            )
            ir_indicators[gc_name] = ir_ind

        return ir_indicators

    # --- AbstractAdapter Methods ---

    def relax_constraint(self, name: str) -> None:
        """
        Temporarily removes a constraint from the model.
        Stores constraint info for later restoration.
        """
        if name not in self._constr_by_name:
            return

        c = self._constr_by_name[name]

        # Store constraint info for restoration
        row = self.model.getRow(c)
        terms = [(row.getVar(i), row.getCoeff(i)) for i in range(row.size())]

        self._relaxed_constraints[name] = {
            "sense": c.Sense,
            "rhs": c.RHS,
            "terms": terms,
            "name": name
        }

        # Remove the constraint
        self.model.remove(c)
        self.model.update()
        del self._constr_by_name[name]

    def restore_constraint(self, name: str) -> None:
        """
        Restores a previously relaxed constraint.
        """
        if name not in self._relaxed_constraints:
            return

        info = self._relaxed_constraints[name]

        # Rebuild the linear expression
        expr = gp.LinExpr()
        for var, coeff in info["terms"]:
            expr += coeff * var

        # Add the constraint back
        if info["sense"] == GRB.LESS_EQUAL:
            c = self.model.addConstr(expr <= info["rhs"], name=name)
        elif info["sense"] == GRB.GREATER_EQUAL:
            c = self.model.addConstr(expr >= info["rhs"], name=name)
        else:
            c = self.model.addConstr(expr == info["rhs"], name=name)

        self.model.update()
        self._constr_by_name[name] = c
        del self._relaxed_constraints[name]

    def get_constraints(self) -> Dict[str, Any]:
        """Return a dictionary of {name: constraint_obj}"""
        return dict(self._constr_by_name)

    def get_model_name(self) -> str:
        """Returns the name of the model"""
        return self.model.ModelName

    def get_constraint_coeffs(self, name: str) -> Dict[str, float]:
        """Return the linear coefficients of a specific constraint"""
        if name not in self._constr_by_name:
            return {}

        c = self._constr_by_name[name]
        row = self.model.getRow(c)

        result = {}
        for i in range(row.size()):
            var = row.getVar(i)
            coeff = row.getCoeff(i)
            result[var.VarName] = float(coeff)

        return result

    def get_variables(self) -> List[VariableInfo]:
        """Returns a list of variables with their bounds and types"""
        result = []
        for v in self.model.getVars():
            cat = TypesVarType.CONTINUOUS
            if v.VType == GRB.INTEGER:
                cat = TypesVarType.INTEGER
            elif v.VType == GRB.BINARY:
                cat = TypesVarType.BINARY
            elif v.VType == GRB.SEMIINT:
                cat = TypesVarType.INTEGER
            # SEMICONT maps to CONTINUOUS (default)

            lb = v.LB if v.LB > -GRB.INFINITY else float("-inf")
            ub = v.UB if v.UB < GRB.INFINITY else float("inf")

            result.append(VariableInfo(
                name=v.VarName,
                low_bound=lb,
                up_bound=ub,
                cat=cat
            ))
        return result

    def solve(self) -> OptymaResult:
        """
        Runs the Gurobi optimizer.
        """
        start_time = time.time()

        # Suppress output for clean CLI experience
        self.model.Params.OutputFlag = 0
        self.model.optimize()

        duration = time.time() - start_time

        # Map Gurobi status to SolverStatus
        status_map = {
            GRB.OPTIMAL: SolverStatus.OPTIMAL,
            GRB.INFEASIBLE: SolverStatus.INFEASIBLE,
            GRB.INF_OR_UNBD: SolverStatus.UNDEFINED,
            GRB.UNBOUNDED: SolverStatus.UNBOUNDED,
            GRB.SUBOPTIMAL: SolverStatus.FEASIBLE,
            GRB.TIME_LIMIT: SolverStatus.FEASIBLE,
            GRB.NODE_LIMIT: SolverStatus.FEASIBLE,
            GRB.SOLUTION_LIMIT: SolverStatus.FEASIBLE,
        }
        final_status = status_map.get(self.model.Status, SolverStatus.UNDEFINED)

        obj_val = None
        variables = {}
        if final_status in [SolverStatus.OPTIMAL, SolverStatus.FEASIBLE]:
            try:
                obj_val = self.model.ObjVal
                for v in self.model.getVars():
                    variables[v.VarName] = v.X
            except Exception:
                pass  # Solution not available

        return OptymaResult(
            status=final_status,
            obj_value=obj_val,
            variables=variables,
            solve_time=duration,
            solver_name="Gurobi"
        )
