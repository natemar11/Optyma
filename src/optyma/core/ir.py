from enum import Enum
from typing import List, Optional, Union, Dict, Any
from pydantic import BaseModel, Field

class VarType(str, Enum):
    CONTINUOUS = "Continuous"
    INTEGER = "Integer"
    BINARY = "Binary"

class Sense(str, Enum):
    MIN = "Minimize"
    MAX = "Maximize"

class ConstraintSense(str, Enum):
    LE = "LE" #<=
    GE = "GE" #>=
    EQ = "EQ" #=

#Track Source
class SourceInfo(BaseModel):
    file_path: str
    line_number: int
    fxn_name: Optional[str] = None
    code_snippet: Optional[str] = None

#Components
class Variable(BaseModel):
    id: str #Internal UUID
    name: str #Display name
    var_type: VarType
    lb: float = Field(default=float("-inf"))
    ub: float = Field(default=float("inf"))

    #For pyomo
    group_name: str #Container/set name
    indicies: List[Union[str, int]] = Field(default_factory=list) # [1, "A"]

    source: Optional[SourceInfo] = None

class LinearTerm(BaseModel):
    var_id: str
    coefficient: float

class LinearExpression(BaseModel):
    terms: List[LinearTerm]
    offset: float = 0.0

class Constraint(BaseModel):
    id: str
    name: str
    group_name: Optional[str] = None # "DemandConstraint"
    indicies: List[Union[str, int]]
    body: LinearExpression
    sense: ConstraintSense
    rhs: float
    source: Optional[SourceInfo] = None

class Objective(BaseModel):
    expression: LinearExpression
    sense: Sense

class OptymaModel(BaseModel):
    name: str
    variables: Dict[str, Variable]
    constraints: Dict[str, Constraint]
    objective: Optional[Objective] = None
    stats: Dict[str, Any] = Field(default_factory=dict)