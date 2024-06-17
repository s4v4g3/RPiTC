from pid import PidController
from pid_state_model import (
    PIDStateModel,
    create_gauges as create_state_gauges,
    update_gauges as update_state_gauges,
)
from pid_config_model import (
    create_gauges as create_config_gauges,
    update_gauges as update_config_gauges,
)
from config_model import ConfigModel
import zmq
from stopwatch import Stopwatch
from data_logger import LoggerMgr, ConsoleColor
import shutil
from mqtt_client import MqttClient, MqttMessage
from prometheus_client import start_http_server, Gauge
import asyncio
import httpx
from output_controllers import get_output_controller_factory
from temp_providers import get_temp_provider_factory

state_gauges = create_state_gauges(Gauge)
config_gauges = create_config_gauges(Gauge)


class SetPointUpdater:
    def __init__(self, entity, ha_url, ha_token):
        self.entity = entity
        self.ha_token = ha_token
        self.set_point = 0
        self.session = httpx.AsyncClient(
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.ha_token}",
            }
        )
        self.ha_url = ha_url

    async def update(self, set_point):
        self.set_point = set_point
        try:
            r = await self.session.post(
                f"{self.ha_url}/api/states/{self.entity}",
                json={
                    "state": float(set_point),
                    "attributes": {"unit_of_measurement": "° F"},
                },
            )
            r.raise_for_status()
        except Exception as e:
            LoggerMgr.warning(str(e))


class ServerApplication(object):
    MQTT_TOPIC_SET_TEMP = "bbq_pit/heat/temperature/set"

    def __init__(
        self,
        config_file,
        temp_provider_factory,
        output_controller_factory,
        pid_controller,
        set_point_updater,
        enable_zmq: bool = False,
    ):
        self.pid_state_model = PIDStateModel()
        self.config_file = config_file
        self.config_model = ConfigModel.load_from_file(self.config_file)
        self.config_model.save_to_file(self.config_file)

        self.set_point_updater = set_point_updater

        LoggerMgr.configure(self.config_model.logging)
        self.oven_temp_provider = temp_provider_factory.CreateTempProvider(
            self.config_model.io_config.oven_temp_provider, "Oven"
        )
        self.opt_temp_providers = []
        for opt_temp_provider_entry in self.config_model.io_config.opt_temp_providers:
            self.opt_temp_providers.append(
                temp_provider_factory.CreateTempProvider(
                    opt_temp_provider_entry.type, opt_temp_provider_entry.label
                )
            )
        self.output_controller = output_controller_factory.CreateOutputController(
            self.config_model.io_config.output_controller
        )

        self.pid = pid_controller
        self.pid_interval = 1.0

        # create zmq server
        self.enable_zmq = enable_zmq
        if enable_zmq:
            ctx = zmq.Context.instance()
            self.socket = ctx.socket(zmq.REP)
            self.socket.bind(self.config_model.io_config.server_address)
            self.poller = zmq.Poller()
            self.poller.register(self.socket, zmq.POLLIN)

        # db connector
        # self.db_engine = DbManager.create_db_engine()

        self.mqtt_client = MqttClient(
            "bbq/status",
            "mosquitto.savage.zone",
            1883,
            subscriptions={self.MQTT_TOPIC_SET_TEMP: self.on_mqtt_message},
        )
        self.pending_set_point = None

    async def __aenter__(self):
        await self.mqtt_client.__aenter__()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.mqtt_client.__aexit__(exc_type, exc_val, exc_tb)
        self.oven_temp_provider.close()
        for opt_temp_provider in self.opt_temp_providers:
            opt_temp_provider.close()
        self.output_controller.close()

    def run_pid(self):
        self.pid.pid_iteration(
            self.pid_interval,
            self.config_model.pid_config,
            self.pid_state_model,
            self.oven_temp_provider,
            self.opt_temp_providers,
            self.output_controller,
        )

    def poll_zmq_message(self):
        if self.enable_zmq:
            ready_sockets = dict(self.poller.poll(int(self.pid_interval * 1000)))
            if self.socket in ready_sockets:
                return self.socket.recv_json()
        return None

    def handle_zmq_request(self):
        received_message = self.poll_zmq_message()
        if received_message:
            LoggerMgr.info(
                "*** received message from client", color=ConsoleColor.OKBLUE
            )
            LoggerMgr.info(
                "*** message = {}".format(received_message),
                color=ConsoleColor.OKBLUE,
            )
            if "pid_config" in received_message:
                self.apply_pid_config(received_message["pid_config"])
            if "pid_state" in received_message:
                self.apply_pid_state(received_message["pid_state"])
        return received_message

    def handle_zmq_response(self, message):
        if message and self.enable_zmq:
            # send reply with state
            LoggerMgr.info(
                "*** sending message back to client", color=ConsoleColor.OKBLUE
            )
            self.socket.send_json(self.pid_state_model.as_dict())

    def apply_logging_config(self, config_msg):
        if "logging" in config_msg:
            log_config = config_msg["logging"]
            try:
                LoggerMgr.configure(self.config_model.logging)
                self.config_model.logging = log_config
                self.config_model.save_to_file(self.config_file)
            except Exception as e:
                LoggerMgr.warning(str(e))

    def apply_pid_state(self, pid_state_msg):
        new_pid_state = self.pid_state_model.copy()

        # apply pid_state_msg to new_pid_state
        try:
            if new_pid_state.apply(pid_state_msg):
                LoggerMgr.info("*** applying new state!", color=ConsoleColor.OKBLUE)
                self.pid_state_model = new_pid_state
            else:
                LoggerMgr.info("*** nothing to apply!", color=ConsoleColor.OKBLUE)
        except ValueError as e:
            LoggerMgr.warning("******** ValueError: {}".format(str(e)))

    def apply_pid_config(self, pid_config_msg):
        new_pid_config = self.config_model.pid_config.copy()

        # apply pid_config_msg to new_pid_config
        try:
            if new_pid_config.apply(pid_config_msg):
                LoggerMgr.info(
                    "*** applying new configuration!", color=ConsoleColor.OKBLUE
                )
                self.config_model.pid_config = new_pid_config
                self.config_model.save_to_file(self.config_file)
            else:
                LoggerMgr.info("*** nothing to apply!", color=ConsoleColor.OKBLUE)
        except ValueError as e:
            LoggerMgr.warning("******** ValueError: {}".format(str(e)))

    async def on_mqtt_message(self, message: MqttMessage):
        if message.topic.value == self.MQTT_TOPIC_SET_TEMP:
            LoggerMgr.info(f"Message from {message.topic}: {message.payload}")
            try:
                payload_str = message.payload.decode()
                LoggerMgr.info(f"Decoded payload: {payload_str}")
                set_point = int(float(payload_str))
                LoggerMgr.info(f"Set point: {set_point}")
                self.pending_set_point = set_point
            except ValueError as e:
                LoggerMgr.warning(f"******** ValueError: {str(e)}")

    async def main_loop(self):
        LoggerMgr.info("Starting ServerApplication.main_loop()")
        async with self:
            self.run_pid()
            iteration = 0

            while True:
                stopwatch = Stopwatch()
                zmq_message = self.handle_zmq_request()

                elapsed = stopwatch.elapsed()
                if elapsed < self.pid_interval:
                    await asyncio.sleep(self.pid_interval - elapsed)

                force_publish = False
                if (
                    self.pending_set_point is not None
                    and self.pending_set_point != self.config_model.pid_config.set_point
                ):
                    await self.set_point_updater.update(self.pending_set_point)
                    pid_config = {"set_point": self.pending_set_point}
                    self.apply_pid_config(pid_config)
                    force_publish = True

                self.run_pid()

                publish_interval = 10
                if iteration % publish_interval == 0 or force_publish:

                    # publish state to MQTT
                    await self.mqtt_client.publish(
                        {
                            **self.config_model.pid_config.model_dump(),
                            **self.pid_state_model.model_dump(),
                        }
                    )

                    # update prometheus gauges
                    update_state_gauges(state_gauges, self.pid_state_model)
                    update_config_gauges(config_gauges, self.config_model.pid_config)

                iteration += 1

                if zmq_message is not None:
                    self.handle_zmq_response(zmq_message)


if __name__ == "__main__":
    import pathlib
    from config_model import AppSettings
    import sys

    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    config_path = pathlib.Path(__file__).parent / "config.yaml"
    config_dir = pathlib.Path(__file__).parent / "/config"
    config_file = config_path.name
    if config_dir.exists() and config_dir.is_dir():
        config_path = config_dir / config_file
        if not config_path.exists():
            shutil.copyfile(config_file, config_path)

    app_settings = AppSettings()
    set_point_updater = SetPointUpdater(
        app_settings.HA_SETPOINT_ENTITY, app_settings.HA_URL, app_settings.HA_TOKEN
    )

    start_http_server(9009)

    app = ServerApplication(
        config_path,
        get_temp_provider_factory(),
        get_output_controller_factory(),
        PidController(),
        set_point_updater,
    )

    asyncio.run(app.main_loop())
