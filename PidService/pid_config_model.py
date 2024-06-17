import copy
import os
import six
import json
from pydantic import BaseModel

__all__ = ["PIDConfigModel", "create_gauges", "update_gauges"]


def create_gauges(gauge_class):
    gauges = {}
    for key in PIDConfigModel().model_dump().keys():
        gauges[key] = gauge_class(f"bbq_config_{key}", f"BBQ Config value of {key}")
    return gauges


def update_gauges(gauges, config_model: "PIDConfigModel"):
    for key in gauges:
        gauges[key].set(config_model.model_dump()[key])


class PIDConfigModel(BaseModel):
    """
    A wrapper for the JSON PID configuration.

    This class wraps a single DUT value in the dut list in the config. This class makes the DUT information into a
    "dot" accessible dict, but also tries to provide documentation on some of the common keys provided in the JSON file.
    """

    set_point: int = 225
    """int: PID set point"""

    kb: float = 0.0
    """float: bias PID constant"""
    kp: float = 5.0
    """float: proportional PID constant"""
    ki: float = 0.005
    """float: integral PID constant"""
    kd: float = 1.0
    """float: derivative PID constant"""
    smooth_coeff: float = 1.0 / 20.0
    """float: running average smoothing coefficient"""
    max_output: float = 100.0
    """float: maximum output"""

    @classmethod
    def convert_json_file_to_model(cls, json_fn, defaults=None):
        """
        Given a JSON PID configuration model, returns an instance of this class representing that file.

        Args:
            json_fn (str): The path to the file
            defaults (dict[str, object]): A mapping of defaults to use. If None, uses the PID_CONFIG_DEFAULTS map.
                Set to an empty dict (`dict()`) to not use any defaults, or pass your own map.

        Returns:
            PIDConfigModel: The PID configuration read from the JSON file.
        """
        if defaults is None:
            defaults = {}
        with open(json_fn, "r") as json_file:
            json_data = json.load(json_file)
        return PIDConfigModel(**{**defaults, **json_data})

    def apply(self, value_dict: dict):
        """
        Apply values from new_dict into self

        Args:
            values:

        Returns:
            True if anything was changed
        """
        anything_changed = False
        for key, value in value_dict.items():
            old_val = getattr(self, key)
            if value != old_val:
                setattr(self, key, value)
                anything_changed = True
        return anything_changed
