#!/usr/bin/env python3
"""Run a study script or module on the on-premise unified-memory machine.

usage: onprem_run.py <script.py | -m module> [arguments...]
CPU and GPU share one memory pool there, so two library defaults are replaced before the target starts:
- safetensors files are read with pread instead of mmap; with mmap the CPU-side copy of every weight read so far
  stays resident while the GPU copy already exists, and a 93 GB checkpoint does not fit;
- a model loaded without a device map is placed on GPU 0 directly instead of on the CPU first.
ONPREM_EXPERTS=<name> also sets the mixture-of-experts implementation of transformers for every model load.
"""
import os
import runpy
import sys

import transformers
from transformers import modeling_utils

library_safe_open = modeling_utils.safe_open
library_from_pretrained = transformers.PreTrainedModel.from_pretrained.__func__


def safe_open(*args, **kwargs):
    if kwargs.get("backend") == "mmap":
        kwargs["backend"] = "pread"
    return library_safe_open(*args, **kwargs)


def from_pretrained(cls, *args, **kwargs):
    kwargs.setdefault("device_map", {"": 0})
    if os.environ.get("ONPREM_EXPERTS"):
        kwargs.setdefault("experts_implementation", os.environ["ONPREM_EXPERTS"])
    return library_from_pretrained(cls, *args, **kwargs)


def main():
    modeling_utils.safe_open = safe_open
    transformers.PreTrainedModel.from_pretrained = classmethod(from_pretrained)
    if sys.argv[1] == "-m":
        sys.argv = sys.argv[2:]
        runpy.run_module(sys.argv[0], run_name="__main__", alter_sys=True)
    else:
        sys.argv = sys.argv[1:]
        sys.path.insert(0, os.path.dirname(os.path.abspath(sys.argv[0])))
        runpy.run_path(sys.argv[0], run_name="__main__")


if __name__ == "__main__":
    main()
