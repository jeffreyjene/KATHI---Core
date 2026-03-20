#!/usr/bin/env python3

import rclpy
from rclpy.node import Node

from geometry_msgs.msg import Twist
from std_msgs.msg import Int32MultiArray

import serial
import time
import logging

PORT = "/dev/kathi_arduino"
BAUD = 115200

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

logger = logging.getLogger("kathi_driver")


class KathiDriver(Node):

    def __init__(self):

        super().__init__("kathi_driver")

        logger.info("Starting KATHI driver")

        ##################################################
        # SERIAL
        ##################################################

        self.ser = None
        self.connect_serial()

        ##################################################
        # ROS INTERFACES
        ##################################################

        # Motor commands
        self.create_subscription(
            Twist,
            "/cmd_vel",
            self.cmd_callback,
            10
        )

        # Servo commands
        self.create_subscription(
            Int32MultiArray,
            "/servo_cmd",
            self.servo_callback,
            10
        )

        ##################################################
        # STATE
        ##################################################

        # Motor command timing (for rate limiting)
        self.last_cmd_time = 0.0

        # Servo command timing (for rate limiting)
        self.last_servo_time = 0.0

        ##################################################
        # OPTIONAL: initial servo position
        ##################################################

        # Send a startup position so everything is centered
        time.sleep(0.5)

        try:
            self.ser.write(b"S 90 90 90\n")
            logger.info("Initialized servos to neutral position")
        except Exception as e:
            logger.warning(f"Failed to send initial servo command: {e}")

    ########################################################
    # SERIAL CONNECTION
    ########################################################

    def connect_serial(self):

        while rclpy.ok():
            try:
                self.ser = serial.Serial(PORT, BAUD, timeout=1)
                time.sleep(2)  # allow Arduino reset
                logger.info(f"Connected to {PORT}")
                return

            except Exception as e:
                logger.warning(f"Waiting for Arduino: {e}")
                time.sleep(1)

    ########################################################
    # CMD_VEL HANDLER (FIXED)
    ########################################################

    def cmd_callback(self, msg):

        now = time.time()

        # limit to 20 Hz
        if now - self.last_cmd_time < 0.05:
            return

        linear = msg.linear.x
        angular = msg.angular.z

        self.last_cmd_time = now

        cmd = f"V {linear:.3f} {angular:.3f}\n"

        logger.info(f"SEND: {cmd.strip()}")

        try:
            self.ser.write(cmd.encode())

        except Exception as e:
            logger.error(f"Serial write error: {e}")
            self.connect_serial()

    ########################################################
    # SERVO HANDLER (SAFE)
    ########################################################

    def servo_callback(self, msg):

        if len(msg.data) < 3:
            return

        s1, s2, s3 = msg.data[:3]

        # Apply limits (same as Arduino)
        s1 = max(0, min(180, s1))
        s2 = max(90, min(130, s2))
        s3 = max(30, min(120, s3))

        now = time.time()

        # limit to 10 Hz
        if now - self.last_servo_time < 0.1:
            return

        self.last_servo_time = now

        cmd = f"S {s1} {s2} {s3}\n"

        logger.info(f"SEND: {cmd.strip()}")

        try:
            self.ser.write(cmd.encode())

        except Exception as e:
            logger.error(f"Serial write error: {e}")
            self.connect_serial()


############################################################

def main(args=None):

    rclpy.init(args=args)

    node = KathiDriver()

    rclpy.spin(node)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()