from __future__ import annotations

import json
import os
import threading
from typing import Any


try:
    import rclpy
    from rclpy.node import Node
    from std_msgs.msg import String

    _ROS_AVAILABLE = True
except Exception:
    _ROS_AVAILABLE = False


class RosBridge:
    def __init__(self) -> None:
        self._enabled = _ROS_AVAILABLE and os.getenv("ROS_ENABLED", "true").lower() in {
            "1",
            "true",
            "yes",
        }
        self._node: Node | None = None
        self._publisher = None
        self._spin_thread: threading.Thread | None = None

    def start(self) -> None:
        if not self._enabled or self._node is not None:
            return
        rclpy.init(args=None)
        self._node = Node("telemetry_agent")
        self._publisher = self._node.create_publisher(String, "telemetry", 10)
        self._spin_thread = threading.Thread(
            target=rclpy.spin,
            args=(self._node,),
            daemon=True,
        )
        self._spin_thread.start()

    def publish(self, payload: dict[str, Any]) -> None:
        if not self._enabled:
            return
        if self._node is None or self._publisher is None:
            self.start()
        if self._publisher is None:
            return
        msg = String()
        msg.data = json.dumps(payload, separators=(",", ":"))
        self._publisher.publish(msg)

    def shutdown(self) -> None:
        if not self._enabled or self._node is None:
            return
        self._node.destroy_node()
        rclpy.shutdown()
        self._node = None


ROS_BRIDGE = RosBridge()
