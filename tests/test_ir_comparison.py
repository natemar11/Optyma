"""
Comparison script to verify that PuLP and Pyomo models produce identical IRs.
This script runs both test scripts and compares the resulting IRs structurally.
"""
import json
from typing import Dict, Any, List
from optyma.adapters.pulp_adapter import PulpAdapter
from optyma.adapters.pyomo_adapter import PyomoAdapter

# Import the models from the test scripts
import pulp as pl
import pyomo.environ as pyo

def create_pulp_model():
    """Create the PuLP test model"""
    model = pl.LpProblem("TestProblem", pl.LpMaximize)
    x = pl.LpVariable("x", lowBound=0, cat=pl.LpContinuous)
    y = pl.LpVariable("y", lowBound=0, cat=pl.LpContinuous)
    model += 3*x + 2*y, "Objective"
    model += x + y <= 10, "Constraint1"
    model += 2*x + y <= 15, "Constraint2"
    return model

def create_pyomo_model():
    """Create the Pyomo test model"""
    model = pyo.ConcreteModel(name="TestProblem")
    model.x = pyo.Var(domain=pyo.NonNegativeReals)
    model.y = pyo.Var(domain=pyo.NonNegativeReals)
    model.objective = pyo.Objective(expr=3*model.x + 2*model.y, sense=pyo.maximize)
    model.constraint1 = pyo.Constraint(expr=model.x + model.y <= 10)
    model.constraint2 = pyo.Constraint(expr=2*model.x + model.y <= 15)
    return model

def normalize_ir_for_comparison(ir_dict: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalize IR dictionary for comparison by:
    - Removing UUIDs (replacing with placeholder)
    - Sorting lists/dicts for consistent comparison
    - Normalizing variable names (handling Pyomo indexing differences)
    """
    normalized = {}
    
    # Normalize variables - create a mapping from old IDs to normalized names
    var_id_map = {}
    normalized_vars = {}
    var_names_sorted = sorted(ir_dict.get("variables", {}).keys())
    
    for idx, var_name in enumerate(var_names_sorted):
        var = ir_dict["variables"][var_name]
        # Extract base name (remove Pyomo indexing like "[None]")
        base_name = var_name.split("[")[0] if "[" in var_name else var_name
        normalized_name = base_name
        
        # Store mapping from old ID to normalized name
        var_id_map[var["id"]] = normalized_name
        
        # Create normalized variable (without ID)
        normalized_var = {
            "name": normalized_name,
            "var_type": var["var_type"],
            "lb": var["lb"],
            "ub": var["ub"],
        }
        normalized_vars[normalized_name] = normalized_var
    
    normalized["variables"] = normalized_vars
    
    # Normalize constraints
    normalized_cons = {}
    for con_name, con in ir_dict.get("constraints", {}).items():
        # Normalize constraint name (remove Pyomo suffixes)
        base_name = con_name.replace("_lb", "").replace("_ub", "")
        
        # Replace variable IDs with normalized names
        # Handle both var_id (IR definition) and variable_id (if adapters use it incorrectly)
        normalized_terms = []
        for term in con["body"]["terms"]:
            var_id = term.get("var_id") or term.get("variable_id")
            if var_id in var_id_map:
                normalized_terms.append({
                    "variable_name": var_id_map[var_id],
                    "coefficient": term["coefficient"]
                })
        
        normalized_con = {
            "name": base_name,
            "body": {
                "terms": sorted(normalized_terms, key=lambda t: t["variable_name"]),
                "offset": con["body"]["offset"]
            },
            "sense": con["sense"],
            "rhs": con["rhs"]
        }
        normalized_cons[base_name] = normalized_con
    
    normalized["constraints"] = normalized_cons
    
    # Normalize objective
    if ir_dict.get("objective"):
        obj = ir_dict["objective"]
        normalized_obj_terms = []
        for term in obj["expression"]["terms"]:
            # Handle both var_id (IR definition) and variable_id (if adapters use it incorrectly)
            var_id = term.get("var_id") or term.get("variable_id")
            if var_id in var_id_map:
                normalized_obj_terms.append({
                    "variable_name": var_id_map[var_id],
                    "coefficient": term["coefficient"]
                })
        
        normalized["objective"] = {
            "expression": {
                "terms": sorted(normalized_obj_terms, key=lambda t: t["variable_name"]),
                "offset": obj["expression"]["offset"]
            },
            "sense": obj["sense"]
        }
    
    return normalized

def compare_irs(ir1_dict: Dict[str, Any], ir2_dict: Dict[str, Any]) -> bool:
    """Compare two normalized IR dictionaries"""
    norm1 = normalize_ir_for_comparison(ir1_dict)
    norm2 = normalize_ir_for_comparison(ir2_dict)
    
    # Compare variables
    if set(norm1["variables"].keys()) != set(norm2["variables"].keys()):
        print(f"Variable names differ: {set(norm1['variables'].keys())} vs {set(norm2['variables'].keys())}")
        return False
    
    for var_name in norm1["variables"]:
        v1 = norm1["variables"][var_name]
        v2 = norm2["variables"][var_name]
        if (v1["var_type"] != v2["var_type"] or 
            abs(v1["lb"] - v2["lb"]) > 1e-10 or 
            abs(v1["ub"] - v2["ub"]) > 1e-10):
            print(f"Variable {var_name} differs: {v1} vs {v2}")
            return False
    
    # Compare constraints
    if set(norm1["constraints"].keys()) != set(norm2["constraints"].keys()):
        print(f"Constraint names differ: {set(norm1['constraints'].keys())} vs {set(norm2['constraints'].keys())}")
        return False
    
    for con_name in norm1["constraints"]:
        c1 = norm1["constraints"][con_name]
        c2 = norm2["constraints"][con_name]
        
        if c1["sense"] != c2["sense"] or abs(c1["rhs"] - c2["rhs"]) > 1e-10:
            print(f"Constraint {con_name} sense/rhs differs: {c1} vs {c2}")
            return False
        
        # Compare terms
        terms1 = sorted(c1["body"]["terms"], key=lambda t: t["variable_name"])
        terms2 = sorted(c2["body"]["terms"], key=lambda t: t["variable_name"])
        
        if len(terms1) != len(terms2):
            print(f"Constraint {con_name} term count differs")
            return False
        
        for t1, t2 in zip(terms1, terms2):
            if (t1["variable_name"] != t2["variable_name"] or 
                abs(t1["coefficient"] - t2["coefficient"]) > 1e-10):
                print(f"Constraint {con_name} term differs: {t1} vs {t2}")
                return False
        
        if abs(c1["body"]["offset"] - c2["body"]["offset"]) > 1e-10:
            print(f"Constraint {con_name} offset differs")
            return False
    
    # Compare objectives
    if bool(norm1.get("objective")) != bool(norm2.get("objective")):
        print("Objective presence differs")
        return False
    
    if norm1.get("objective"):
        o1 = norm1["objective"]
        o2 = norm2["objective"]
        
        if o1["sense"] != o2["sense"]:
            print(f"Objective sense differs: {o1['sense']} vs {o2['sense']}")
            return False
        
        terms1 = sorted(o1["expression"]["terms"], key=lambda t: t["variable_name"])
        terms2 = sorted(o2["expression"]["terms"], key=lambda t: t["variable_name"])
        
        if len(terms1) != len(terms2):
            print("Objective term count differs")
            return False
        
        for t1, t2 in zip(terms1, terms2):
            if (t1["variable_name"] != t2["variable_name"] or 
                abs(t1["coefficient"] - t2["coefficient"]) > 1e-10):
                print(f"Objective term differs: {t1} vs {t2}")
                return False
        
        if abs(o1["expression"]["offset"] - o2["expression"]["offset"]) > 1e-10:
            print("Objective offset differs")
            return False
    
    return True

def main():
    """Main comparison function"""
    print("=" * 60)
    print("IR Comparison Test: PuLP vs Pyomo")
    print("=" * 60)
    
    # Create models
    print("\n1. Creating PuLP model...")
    pulp_model = create_pulp_model()
    pulp_adapter = PulpAdapter(pulp_model)
    pulp_ir = pulp_adapter.get_ir()
    pulp_dict = pulp_ir.model_dump()
    
    print("2. Creating Pyomo model...")
    pyomo_model = create_pyomo_model()
    pyomo_adapter = PyomoAdapter(pyomo_model)
    pyomo_ir = pyomo_adapter.get_ir()
    pyomo_dict = pyomo_ir.model_dump()
    
    print("3. Comparing IRs...")
    are_identical = compare_irs(pulp_dict, pyomo_dict)
    
    print("\n" + "=" * 60)
    if are_identical:
        print("✓ SUCCESS: IRs are structurally identical!")
    else:
        print("✗ FAILURE: IRs differ (see details above)")
    print("=" * 60)
    
    # Print normalized versions for debugging
    print("\nNormalized PuLP IR:")
    print(json.dumps(normalize_ir_for_comparison(pulp_dict), indent=2, default=str))
    print("\nNormalized Pyomo IR:")
    print(json.dumps(normalize_ir_for_comparison(pyomo_dict), indent=2, default=str))
    
    return are_identical

if __name__ == "__main__":
    success = main()
    exit(0 if success else 1)

