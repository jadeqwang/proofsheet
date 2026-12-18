"""video-toolkit: make ctranslate2 (faster-whisper) find the CUDA libs shipped in the nvidia pip wheels
without LD_LIBRARY_PATH. Preloads cuBLAS/cuDNN with RTLD_GLOBAL the first time ctranslate2 is imported."""
import sys, importlib.abc

class _CudaPreload(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name != "ctranslate2":
            return None
        sys.meta_path.remove(self)
        try:
            import ctypes, os, glob, site
            for sp in site.getsitepackages():
                for pat in ("nvidia/cublas/lib/libcublasLt.so.*", "nvidia/cublas/lib/libcublas.so.*",
                            "nvidia/cudnn/lib/libcudnn*.so.*"):
                    for lib in sorted(glob.glob(os.path.join(sp, pat))):
                        try: ctypes.CDLL(lib, mode=ctypes.RTLD_GLOBAL)
                        except OSError: pass
        except Exception:
            pass
        return None

sys.meta_path.insert(0, _CudaPreload())
