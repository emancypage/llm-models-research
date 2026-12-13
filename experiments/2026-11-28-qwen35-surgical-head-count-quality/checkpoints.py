"""Use the fit receipt to distinguish accepted exports from diagnostic snapshots."""
import json


def fitted_checkpoint(work, arm, *, diagnostic=False):
    folder = work / arm
    state = json.loads((folder / "fit.json").read_text())
    if state["arm"] != arm:
        raise ValueError(f"Wrong fit receipt for {arm}")
    if diagnostic:
        if state.get("status") != "failed" or not state.get("post_excise"):
            raise ValueError(f"No rejected fit with a diagnostic snapshot for {arm}")
        model = folder / "post-excise"
    else:
        if state.get("status") != "exported":
            raise ValueError(f"No accepted export for {arm}")
        model = folder / "export"
    if not (model / "config.json").is_file():
        raise FileNotFoundError(model / "config.json")
    return model, state
