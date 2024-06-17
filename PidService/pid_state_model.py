import copy
import os

import six
import json

import yaml

from dot_dict import DotDict
from pydantic import BaseModel

__all__ = ["PIDStateModel", "create_gauges", "update_gauges"]


def create_gauges(gauge_class):
    gauges = {}
    for key in [
        "last_oven_temp",
        "avg_oven_temp",
        "output",
        "error_sum",
    ]:
        gauges[key] = gauge_class(f"bbq_state_{key}", f"BBQ State value of {key}")
    return gauges


def update_gauges(gauges, state_model: "PIDStateModel"):
    for key in gauges:
        gauges[key].set(state_model.model_dump()[key])


class PIDStateModel(BaseModel):
    """
    A wrapper for the JSON PID state

    This class wraps a single DUT value in the dut list in the config. This class makes the DUT information into a
    "dot" accessible dict, but also tries to provide documentation on some of the common keys provided in the JSON file.
    """

    last_oven_temp: float = 0.0
    """float: last oven temperature"""

    avg_oven_temp: float = 0.0
    """float: avg oven temperature"""

    output: float = 0.0
    """float: PID output"""

    p_term: float = 0.0
    """float: proportional term"""

    d_term: float = 0.0
    """float: derivative term"""

    i_term: float = 0.0
    """float: integral term"""

    error_sum: float = 0.0
    """float: sum of PID errors"""

    opt_probe_temps: dict = {}
    """dict: optional probe temperatures - key=label, value=temperature"""

    @classmethod
    def convert_yaml_file_to_model(cls, yaml_fn, defaults=None):
        """
        Given a JSON PID configuration model, returns an instance of this class representing that file.

        Args:
            json_fn (str): The path to the file
            defaults (dict[str, object]): A mapping of defaults to use. If None, uses the PID_CONFIG_DEFAULTS map.
                Set to an empty dict (`dict()`) to not use any defaults, or pass your own map.

        Returns:
            PIDStateModel: The DUT configurations read from the JSON file.
        """

        with open(yaml_fn, "r") as f:
            cfg_data = yaml.safe_load(f)

        return cls(**cfg_data)
