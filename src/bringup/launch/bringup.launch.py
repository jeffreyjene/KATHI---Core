from launch import LaunchDescription
from launch_ros.actions import Node
from launch.actions import ExecuteProcess
from ament_index_python.packages import get_package_share_directory
import os


def generate_launch_description():

    teleop_config = os.path.join(
        get_package_share_directory('control'),
        'config',
        'teleop.yaml'
    )

    # ✅ DEFINE THIS FIRST
    set_audio = ExecuteProcess(
        cmd=[
            'bash', '-c',
            'until pactl info >/dev/null 2>&1; do sleep 1; done; '
            'SINK=$(pactl list short sinks | grep -i usb | awk \'{print $2}\' | head -n 1); '
            'SOURCE=$(pactl list short sources | grep -i usb | awk \'{print $2}\' | head -n 1); '
            'echo "Using sink: $SINK"; '
            'echo "Using source: $SOURCE"; '
            '[ -n "$SINK" ] && pactl set-default-sink $SINK; '
            '[ -n "$SOURCE" ] && pactl set-default-source $SOURCE;'
        ],
        output='screen'
    )

    return LaunchDescription([

        set_audio,  # ✅ NOW it exists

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

    ])