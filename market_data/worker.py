import contextlib
import json
import sys
from .providers import OPERATIONS

def main():
    op,*args=json.load(sys.stdin)
    if op not in OPERATIONS: raise ValueError("unknown operation")
    with contextlib.redirect_stdout(sys.stderr):
        result=OPERATIONS[op](*args)
    json.dump(result,sys.stdout,ensure_ascii=False,allow_nan=False)

if __name__=="__main__": main()
