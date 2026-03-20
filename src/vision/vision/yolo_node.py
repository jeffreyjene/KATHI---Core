#!/usr/bin/env python3

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

import json
import numpy as np
import cv2
import pyrealsense2 as rs

from ultralytics import YOLO


class YoloNode(Node):

    def __init__(self):
        super().__init__('yolo_node')

        ##################################################
        # ROS publisher
        ##################################################

        self.pub = self.create_publisher(String, '/detections', 10)

        ##################################################
        # YOLO MODEL
        ##################################################

        self.model = YOLO("yolov8n.pt")

        self.get_logger().info("YOLOv8 model loaded")

        ##################################################
        # REALSENSE SETUP
        ##################################################

        self.pipeline = rs.pipeline()
        config = rs.config()

        config.enable_stream(rs.stream.color, 640, 480, rs.format.bgr8, 30)
        config.enable_stream(rs.stream.depth, 640, 480, rs.format.z16, 30)

        self.align = rs.align(rs.stream.color)

        self.pipeline.start(config)

        self.get_logger().info("RealSense camera started")

        ##################################################
        # TIMER LOOP
        ##################################################

        self.timer = self.create_timer(0.05, self.loop)  # ~20 FPS

        self.get_logger().info("YOLO node running 🚀")

    ########################################################

    def loop(self):

        frames = self.pipeline.wait_for_frames()
        aligned_frames = self.align.process(frames)

        color_frame = aligned_frames.get_color_frame()
        depth_frame = aligned_frames.get_depth_frame()

        if not color_frame or not depth_frame:
            return

        frame = np.asanyarray(color_frame.get_data())

        ####################################################
        # RUN YOLO
        ####################################################

        results = self.model(frame, verbose=False)

        detections = []

        ####################################################
        # PARSE RESULTS
        ####################################################

        for r in results:

            if r.boxes is None:
                continue

            for box in r.boxes:

                cls = int(box.cls[0])
                conf = float(box.conf[0])

                if conf < 0.05:
                    continue

                x1, y1, x2, y2 = map(int, box.xyxy[0])

                label = self.model.names[cls]

                ################################################
                # CENTER + DEPTH
                ################################################

                cx = int((x1 + x2) / 2)
                cy = int((y1 + y2) / 2)

                # Clamp to valid range
                cx = max(0, min(cx, 639))
                cy = max(0, min(cy, 479))

                distance = depth_frame.get_distance(cx, cy)

                ################################################
                # BUILD DETECTION
                ################################################

                detections.append({
                    "class": label,
                    "conf": conf,
                    "x": x1,
                    "y": y1,
                    "w": x2 - x1,
                    "h": y2 - y1,
                    "cx": cx,
                    "cy": cy,
                    "depth": float(distance)
                })

        ####################################################
        # PUBLISH
        ####################################################

        msg = String()
        msg.data = json.dumps({
            "frame_w": frame.shape[1],
            "frame_h": frame.shape[0],
            "detections": detections
        })

        self.pub.publish(msg)

        # DEBUG VIEW
        debug_frame = frame.copy()

        for d in detections:
            x = d["x"]
            y = d["y"]
            w = d["w"]
            h = d["h"]

            cv2.rectangle(debug_frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
            cv2.putText(debug_frame, d["class"], (x, y - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

        cv2.imshow("YOLO Debug", debug_frame)
        cv2.waitKey(1)

    ########################################################

    def destroy_node(self):
        self.pipeline.stop()
        super().destroy_node()


############################################################

def main(args=None):

    rclpy.init(args=args)

    node = YoloNode()

    rclpy.spin(node)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()