import json
from dot_dict import DotDict
import yaml
from pid_config_model import PIDConfigModel
import os
from typing import List, Dict
import pathlib
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv


__all__ = ["ConfigModel", "CONFIG_DEFAULTS", "AppSettings"]

_ = load_dotenv()


class AppSettings(BaseSettings):
    HA_URL: str = "https://homeassistant.savage.zone"
    HA_TOKEN: str
    HA_SETPOINT_ENTITY: str = "input_number.bbq_temperature_set_point"
    PIGPIO_ADDR: str = "pibbq.savage.zone"
    PIGPIO_PORT: int = 8888
    TZ: str = "America/Chicago"
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


class TempProviderModel(BaseModel):
    label: str
    type: str


class IOConfigModel(BaseModel):
    server_address: str = "tcp://*:12355"
    """str: server address"""

    oven_temp_provider: str = "MockTempProvider"
    """str: oven temperature provider class"""

    output_controller: str = "MockOutputController"
    """str: output controller class"""

    opt_temp_providers: List[TempProviderModel] = []
    """list[TempProviderModel]: optional temp providers """


class ConfigModel(BaseModel):
    pid_config: PIDConfigModel
    """PIDConfigModel: PID Config"""

    io_config: IOConfigModel
    """IOConfigModel: io configuration"""

    logging: dict

    @classmethod
    def load_from_file(cls, yaml_fn) -> "ConfigModel":
        """

        Args:
            yaml_fn:

        Returns:
            ConfigModel: The configuration read from the YAML file.
        """
        with open(yaml_fn, "r") as yaml_file:
            yaml_data = yaml.safe_load(yaml_file)
        return cls(**yaml_data)

    def save_to_file(self, yaml_fn):
        """

        Args:
            yaml_fn:
        """
        with open(yaml_fn, "w") as yaml_file:
            yaml.dump(self.model_dump(), yaml_file)


CONFIG_DEFAULTS = {
    "pid_config": {},
    "io_config": {
        "server_address": "tcp://*:12355",
        "oven_temp_provider": "MockTempProvider",
        "output_controller": "MockOutputController",
        "opt_temp_providers": [{"label": "Food Probe 1", "type": "MockTempProvider"}],
    },
    "logging": {
        "version": 1,
        "formatters": {
            "default": {
                "format": "%(asctime)s - %(levelname)s - %(message)s",
                "datefmt": "%Y-%m-%d %H:%M:%S",
            }
        },
        "handlers": {
            "console": {
                "level": "DEBUG",
                "class": "logging.StreamHandler",
                "formatter": "default",
                "stream": "ext://sys.stdout",
            },
            "file": {
                "level": "DEBUG",
                "class": "logging.handlers.RotatingFileHandler",
                "formatter": "default",
                "filename": "log.txt",
                "maxBytes": 1024,
                "backupCount": 3,
            },
        },
        "loggers": {"": {"level": "DEBUG", "handlers": ["console", "file"]}},
        "disable_existing_loggers": True,
    },
}


class IOConfigModel1(DotDict):
    server_address = None  # type: str
    """str: server address"""

    oven_temp_provider = None  # type: str
    """str: oven temperature provider class"""

    output_controller = None  # type: str
    """str: output controller class"""

    opt_temp_providers = None  # type: list[(str,str)]
    """list[(str,str)]: optional temp providers (list of tuple with provider class and label)"""


class ConfigModel1(DotDict):
    env_config = None  # type: dict
    """dict: Environment Config"""

    pid_config = None  # type: PIDConfigModel
    """PIDConfigModel: PID Config"""

    io_config = None  # type: IOConfigModel
    """IOConfigModel: io configuration"""

    @classmethod
    def load_from_file(cls, json_fn):
        """

        Args:
            json_fn:

        Returns:
            ConfigModel: The configuration read from the JSON file.
        """
        if os.path.isfile(json_fn):
            config_model = cls.convert_json_file_to_model(json_fn)
        else:
            config_model = cls.convert_json_data_to_model({})
            config_model.save_to_file(json_fn)
        io_config = config_model.io_config
        config_model.io_config = DotDict.convert_dict_to_dot_dict(io_config)
        pid_config = config_model.pid_config
        config_model.pid_config = PIDConfigModel.convert_json_data_to_model(pid_config)
        return config_model

    @classmethod
    def convert_json_data_to_model(cls, json_data, defaults=None):
        """

        Args:
            json_data:
            defaults:

        Returns:
            ConfigModel: The configuration converted from JSON
        """
        if defaults is None:
            defaults = CONFIG_DEFAULTS
        for default in defaults:
            default_value = defaults[default]
            if default not in json_data:
                json_data[default] = default_value
        return DotDict.convert_dict_to_dot_dict(json_data)

    @classmethod
    def convert_json_file_to_model(cls, json_fn, defaults=None):
        """
        Given a JSON configuration model, returns an instance of this class representing that file.

        Args:
            json_fn (str): The path to the file
            defaults (dict[str, object]): A mapping of defaults to use. If None, uses the CONFIG_DEFAULTS map.
                Set to an empty dict (`dict()`) to not use any defaults, or pass your own map.

        Returns:
            ConfigModel: The configuration read from the JSON file.
        """
        with open(json_fn, "r") as json_file:
            json_data = json.load(json_file)

        return cls.convert_json_data_to_model(json_data, defaults)
