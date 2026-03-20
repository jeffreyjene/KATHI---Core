#!/usr/bin/env python3

import rclpy
from rclpy.node import Node

from std_msgs.msg import String, Int32MultiArray
from geometry_msgs.msg import Twist

import json
import time


class BallTracker(Node):

    def __init__(self):

        super().__init__("ball_tracker")

        ##################################################
        # ROS
        ##################################################

        self.sub = self.create_subscription(
            String,
            "/detections",
            self.detection_callback,
            10
        )

        self.cmd_pub = self.create_publisher(Twist, "/cmd_vel", 10)

        self.servo_pub = self.create_publisher(
            Int32MultiArray,
            "/servo_cmd",
            10
        )

        self.voice_pub = self.create_publisher(
            String,
            "/kathi_say",
            10
        )

        ##################################################
        # STATE
        ##################################################

        self.camera_tilt = 80
        self.last_servo_time = 0.0

        self.started = False
        self.state = "SEARCHING"

        ##################################################

        self.create_timer(1.0, self.startup_once)

        self.get_logger().info("Ball tracker ready 🚀")

    ########################################################

    def startup_once(self):
        if not self.started:
            self.say("Searching")
            self.started = True

    def say(self, text):
        self.voice_pub.publish(String(data=text))

    ########################################################

    def publish_servos(self):
        msg = Int32MultiArray()
        msg.data = [90, 90, int(self.camera_tilt)]
        self.servo_pub.publish(msg)

    ########################################################

    def detection_callback(self, msg):

        if self.state == "ARRIVED":
            return

        data = json.loads(msg.data)

        frame_w = data["frame_w"]
        frame_h = data["frame_h"]
        detections = data["detections"]

        ####################################################
        # Find ball
        ####################################################

        ball = None

        for d in detections:
            if d["class"] in ["sports ball", "apple", "orange", "frisbee", "donut"]:
                ball = d
                break

        ####################################################
        # SEARCHING
        ####################################################

        if ball is None:
            twist = Twist()
            twist.angular.z = 0.4
            self.cmd_pub.publish(twist)
            return

        ####################################################
        # TRACKING
        ####################################################

        cx = ball["cx"]
        cy = ball["cy"]
        distance = ball.get("depth", 0.0)

        error_x = (cx - frame_w / 2) / (frame_w / 2)
        error_y = (cy - frame_h / 2) / (frame_h / 2)

        twist = Twist()

        ####################################################
        # Steering
        ####################################################

        twist.angular.z = -0.6 * error_x

        ####################################################
        # Forward motion
        ####################################################

        if distance == 0.0:
            twist.linear.x = 0.1
        elif distance > 0.6:
            twist.linear.x = 0.25
        elif distance > 0.3:
            twist.linear.x = 0.18
        else:
            twist.linear.x = 0.0

        self.cmd_pub.publish(twist)

        ####################################################
        # CAMERA FIX (correct direction)
        ####################################################

        if abs(error_y) < 0.05:
            error_y = 0.0

        TILT_SPEED = 0.5

        # FIXED SIGN HERE
        self.camera_tilt -= TILT_SPEED * error_y

        self.camera_tilt = max(30, min(120, self.camera_tilt))

        ####################################################
        # SERVO RATE LIMIT
        ####################################################

        now = time.time()

        if now - self.last_servo_time > 0.1:
            self.publish_servos()
            self.last_servo_time = now

        ####################################################
        # ARRIVAL
        ####################################################

        if distance > 0 and distance < 0.2:
            self.cmd_pub.publish(Twist())

            self.say("ball found")

            self.state = "ARRIVED"

            self.get_logger().info(f"Arrived at {distance:.2f}m")


def main(args=None):

    rclpy.init(args=args)

    node = BallTracker()

    rclpy.spin(node)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()