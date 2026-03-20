from launch import LaunchDescription
from launch_ros.actions import Node
from launch.actions import ExecuteProcess, TimerAction
from ament_index_python.packages import get_package_share_directory
import os


def generate_launch_description():

    ##################################################
    # CONFIG (EDIT THIS)
    ##################################################

    JETSON_USER = "jeffreyjene"
    JETSON_IP = "192.168.50.2"  
    YOLO_PKG = "vision"         
    YOLO_EXEC = "yolo_node"

    ##################################################

    teleop_config = os.path.join(
        get_package_share_directory('control'),
        'config',
        'teleop.yaml'
    )

    ##################################################
    # AUDIO SETUP
    ##################################################
    set_audio = ExecuteProcess(
        cmd=[
            'bash', '-c',
            '''
            echo "Waiting for PulseAudio..."
            until pactl info >/dev/null 2>&1; do sleep 1; done;

            echo "Selecting audio devices..."

            # 🔊 Exact speaker (KTMicro)
            SINK=$(pactl list short sinks | grep "KTMicro" | grep analog-stereo | awk '{print $2}' | head -n 1)

            # 🎤 Matching mic
            SOURCE=$(pactl list short sources | grep "KTMicro" | grep input | awk '{print $2}' | head -n 1)

            echo "Using sink: $SINK"
            echo "Using source: $SOURCE"

            if [ -n "$SINK" ]; then
                pactl set-default-sink "$SINK"
                pactl set-sink-volume "$SINK" 120%
            else
                echo "WARNING: No matching sink found"
            fi

            if [ -n "$SOURCE" ]; then
                pactl set-default-source "$SOURCE"
            else
                echo "WARNING: No matching source found"
            fi

            echo "Audio setup complete"
            '''
        ],
        output='screen'
    )

    ##################################################
    # REMOTE YOLO START (JETSON)
    ##################################################



    ##################################################
    # LAUNCH
    ##################################################

    return LaunchDescription([

        set_audio,

        Node(
            package='joy',
            executable='joy_node',
            output='screen'
        ),

        Node(
            package='teleop_twist_joy',
            executable='teleop_node',
            parameters=[teleop_config],
            output='screen'
        ),

        Node(
            package='voice',
            executable='kathi_voice',
            output='screen'
        ),

        Node(
            package='control',
            executable='base_driver',
            output='screen'
        ),

        ##################################################
        # 🔥 NEW: START YOLO ON JETSON
        ##################################################

        
    ])