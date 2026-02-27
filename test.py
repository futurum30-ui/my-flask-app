import sys, site
import numpy, importlib
print("Python:", sys.executable)
print("sys.path:")
print("\n".join(sys.path))
print("site-packages:", site.getsitepackages() if hasattr(site, "getsitepackages") else "N/A")
print("USER_SITE:", site.getusersitepackages() if hasattr(site, "getusersitepackages") else "N/A")
print("numpy:", numpy.__version__, numpy.__file__)
try:
    xarray = importlib.import_module("xarray")
    print("xarray:", xarray.__version__, xarray.__file__)
except Exception as e:
    print("xarray import error:", e)
