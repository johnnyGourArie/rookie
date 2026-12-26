"""python inside.py DUMP SECONDS module args...: runs a module and writes where every thread is, if it takes long."""
import faulthandler, os, runpy, sys
dump, seconds, module = sys.argv[1], float(sys.argv[2]), sys.argv[3]
faulthandler.dump_traceback_later(seconds, repeat=False, file=open(dump, "w"))
sys.path.insert(0, os.getcwd())
sys.argv = [module, *sys.argv[4:]]
runpy.run_module(module, run_name="__main__", alter_sys=True)
