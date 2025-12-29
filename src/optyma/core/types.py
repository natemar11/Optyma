from enum import Enum, auto
from typing import List, Optional
from pydantic import BaseModel, Field
import uuid
import datetime as dt

class SolverStatus(Enum):
    OPTIMAL="OPTIMAL"
    FEASIBLE="FEASIBLE"
    INFEASIBLE = "INFEASIBLE"
    UNBOUNDED = "UNBOUNDED"
    UNDEFINED = "UNDEFINED"
    ERROR = "ERROR"

class OptymaResult(BaseModel):
    """Result object returned by all wrappers"""
    run_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: dt.datetime = Field(default_factory=dt.datetime.now)
    status: SolverStatus
    obj_value: Optional[float] = None
    solve_time: float=0.0
    solver_name: str = "Unknown"

class ConflictReport(BaseModel):
    """Debugger output"""
    is_infeasible: bool
    conflict_found: bool = False
    #Constraints that make the conflict
    conflicting_constraints: List[str] = Field(default_factory=list)
    expanation: str=""

class VariableInfo(BaseModel):
    """Standardized rep of var for linting"""
    name: str
    low_bound: float
    up_bound: float


