import inspect
import sys
from pathlib import Path
from functools import wraps

def capture_source():
    """Finds the user's code definition by walking up the stack"""
    stack = inspect.stack()
    for frame in stack:
        filename = frame.filename
        #Files to ignore
        if any(x in filename for x in ["optyma", "importlib", "contextlib", "pulp", "pyomo", "ortools"]):
            continue

        return {
            "file_path": str(Path(filename).resolve()),
            "line_number": frame.lineno,
            "function_name": frame.function,
            "code_snippet": frame.code_context[0].strip() if frame.code_context else None
        }
    return None

class LibrarySpy:
    """Monkey patcher"""
    def __init__(self, module, class_name):
        self.module = module
        self.class_name = class_name
        self.original_init = getattr(module, class_name).__init__

    def patch(self):
        original = self.original_init

        @wraps(original)
        def patched_init(obj,*args, **kwargs):
            original(obj, *args, **kwargs)
            
            #Attach metadata
            if not hasattr(obj, "_optyma_source"):
                obj._optyma_source = capture_source()

        setattr(self.module, self.class_name, patched_init)

