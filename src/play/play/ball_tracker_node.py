#!/usr/bin/env python3

import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from geometry_msgs.msg import Twist

import json
import time


class BallTracker(Node):

    def __init__(self):

        super().__init__("ball_tracker")

        self.sub = self.create_subscription(
            String,
            "/detections",
            self.detection_callback,
            10
        )

        self.cmd_pub = self.create_publisher(Twist, "/cmd_vel", 10)
        self.voice_pub = self.create_publisher(String, "/kathi_say", 10)

        self.state = "SEARCHING"

        self.started = False
        self.create_timer(1.0, self.startup_once)

        self.last_seen_time = 0.0
        self.last_ball = None
        self.lost_timeout = 1.0

        self.get_logger().info("Ball tracker (depth) ready")

    ########################################################

    def startup_once(self):
        if not self.started:
            self.say("Searching")
            self.started = True

    def say(self, text):
        self.voice_pub.publish(String(data=text))

    ########################################################

    def detection_callback(self, msg):

        if self.state == "ARRIVED":
            return

        data = json.loads(msg.data)

        frame_w = data["frame_w"]
        detections = data["detections"]

        valid_labels = ["sports ball", "apple", "orange"]

        ball = None

        for d in detections:

            if d["class"] in valid_labels and d["conf"] > 0.5:

                aspect_ratio = d["w"] / max(d["h"], 1)

                if 0.5 < aspect_ratio < 1.5:
                    ball = d
                    break

        ####################################################
        # MEMORY
        ####################################################

        if ball is not None:
            self.last_seen_time = time.time()
            self.last_ball = ball

        now = time.time()

        if ball is None:

            if (now - self.last_seen_time) < self.lost_timeout and self.last_ball is not None:
                ball = self.last_ball
            else:
                twist = Twist()
                twist.angular.z = 0.4
                self.cmd_pub.publish(twist)
                return

        ####################################################
        # TRACKING
        ####################################################

        cx = ball["cx"]
        distance = ball.get("depth", 0.0)

        error = (cx - frame_w / 2) / (frame_w / 2)

        twist = Twist()

        twist.angular.z = -0.6 * error

        ####################################################
        # BAD DEPTH HANDLING
        ####################################################

        if distance == 0.0:
            twist.linear.x = 0.05
            self.cmd_pub.publish(twist)
            return

        ####################################################
        # ARRIVAL CONDITION (REAL METERS)
        ####################################################

        if distance < 0.30:

            twist.linear.x = 0.0
            twist.angular.z = 0.0

            self.cmd_pub.publish(twist)

            self.say("ball found")

            self.state = "ARRIVED"

            self.get_logger().info(f"Arrived at {distance:.2f} meters")

            return

        ####################################################
        # SMART SPEED CONTROL
        ####################################################

        if distance > 1.0:
            twist.linear.x = 0.3
        elif distance > 0.6:
            twist.linear.x = 0.15
        else:
            twist.linear.x = 0.08

        self.cmd_pub.publish(twist)


############################################################

def main(args=None):

    rclpy.init(args=args)

    node = BallTracker()

    rclpy.spin(node)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()