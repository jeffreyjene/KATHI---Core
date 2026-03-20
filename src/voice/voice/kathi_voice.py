#!/usr/bin/env python3

import rclpy
from rclpy.node import Node
from std_msgs.msg import Float32, String

import time
import threading
import subprocess
import requests
import datetime
import numpy as np

import sounddevice as sd
import pvporcupine
from faster_whisper import WhisperModel

from queue import Queue


############################################################
# CONFIG
############################################################

ACCESS_KEY = "YT4QQff0wPaiIg/G+PnrASeoIPlhG8c6T0pUXEtWOA5YexQ1cQ73dg=="
KEYWORD_PATH = "/home/jeffreyjene/KATHI/kathy.ppn"

PIPER_PATH = "/home/jeffreyjene/piper/piper"
PIPER_MODEL = "/home/jeffreyjene/piper_voices/en_US-lessac-medium.onnx"

OLLAMA_MODEL = "phi"

MIC_DEVICE = "default"

############################################################


class KathiVoice(Node):

    def __init__(self):

        super().__init__("kathi_voice")

        self.voltage = None
        ####################################################
        # LOW BATTERY WARNING
        ####################################################

        self.low_battery_threshold = 11.2
        self.low_battery_triggered = False
        self.last_low_battery_time = 0
        self.low_battery_cooldown = 30.0  # seconds

        ####################################################
        # AUDIO STATE
        ####################################################

        self.ignore_audio = False
        self.last_speech_time = 0
        self.speaking = False

        ####################################################
        # SPEECH QUEUE (FIXES YOUR BUG)
        ####################################################

        self.speech_queue = Queue()

        self.create_subscription(
            String,
            "/kathi_say",
            self.enqueue_speech,
            10
        )

        threading.Thread(target=self.speech_worker, daemon=True).start()

        ####################################################
        # AUDIO DEVICE
        ####################################################

        device_info = sd.query_devices(MIC_DEVICE, 'input')
        self.MIC_RATE = int(device_info['default_samplerate'])

        ####################################################
        # PORCUPINE
        ####################################################

        self.porcupine = pvporcupine.create(
            access_key=ACCESS_KEY,
            keyword_paths=[KEYWORD_PATH]
        )

        ####################################################
        # WHISPER
        ####################################################

        self.whisper = WhisperModel("base.en", compute_type="int8")

        ####################################################
        # ROS
        ####################################################

        self.create_subscription(
            Float32,
            "/battery_voltage",
            self.voltage_callback,
            10
        )

        self.get_logger().info("Voice system ready")

        # Say startup message safely via queue
        self.speech_queue.put("Kathy robot is now online and ready")

        threading.Thread(target=self.listen, daemon=True).start()

    ########################################################
    # SPEECH QUEUE HANDLER
    ########################################################

    def enqueue_speech(self, msg):
        self.speech_queue.put(msg.data)

    def speech_worker(self):

        while rclpy.ok():
            
            text = self.speech_queue.get()

            try:
                self.say(text)
            except Exception as e:
                self.get_logger().error(f"Speech error: {e}")

    ########################################################
    # TTS (SAFE)
    ########################################################

    def say(self, text):

        if self.speaking:
            return

        self.speaking = True
        self.ignore_audio = True

        self.get_logger().info(f"KATHY says: {text}")

        piper = subprocess.Popen(
            [PIPER_PATH, "--model", PIPER_MODEL, "--output-raw"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE
        )

        aplay = subprocess.Popen(
            ["aplay", "-r", "22050", "-f", "S16_LE", "-t", "raw", "-"],
            stdin=piper.stdout
        )

        piper.stdin.write(text.encode())
        piper.stdin.close()

        piper.wait()
        aplay.wait()

        self.last_speech_time = time.time()

        time.sleep(0.8)

        self.ignore_audio = False
        self.speaking = False

    #########################################################
    # WAKE TONE
    #########################################################

    def play_listen_tone(self):

        samplerate = 44100

        def tone(freq, duration, volume=0.3):
            t = np.linspace(0, duration, int(samplerate * duration), False)
            wave = np.sin(freq * 2 * np.pi * t) * volume
            return (wave * 32767).astype(np.int16)

        sound = np.concatenate([
            tone(600, 0.07),
            np.zeros(int(samplerate * 0.03), dtype=np.int16),
            tone(1000, 0.08)
        ])

        sd.play(sound, samplerate)
        sd.wait()

    ########################################################
    # LISTENER (UNCHANGED LOGIC, NOW STABLE)
    ########################################################

    def listen(self):

        with sd.InputStream(
                samplerate=self.porcupine.sample_rate,
                device=MIC_DEVICE,
                channels=1,
                dtype="int16") as stream:

            while rclpy.ok():

                #print("Listening loop running...")

                if self.ignore_audio or (time.time() - self.last_speech_time < 1.2):
                    stream.read(self.porcupine.frame_length)
                    continue

                pcm = stream.read(self.porcupine.frame_length)[0]
                pcm = np.frombuffer(pcm, dtype=np.int16)

                #print("Volume:", np.max(np.abs(pcm)))

                keyword_index = self.porcupine.process(pcm)

                if keyword_index >= 0:

                    self.get_logger().info("Wake word detected")

                    self.ignore_audio = True
                    self.play_listen_tone()
                    time.sleep(0.2)
                    self.ignore_audio = False

                    ################################################
                    # RECORD COMMAND
                    ################################################

                    audio_frames = []
                    last_voice_time = time.time()

                    while True:

                        frame = stream.read(self.porcupine.frame_length)[0]
                        pcm = np.frombuffer(frame, dtype=np.int16)

                        audio_frames.append(pcm)

                        volume = np.max(np.abs(pcm))

                        if volume > 200:
                            last_voice_time = time.time()

                        if time.time() - last_voice_time > 0.8:
                            break

                    if not audio_frames:
                        continue

                    audio = np.concatenate(audio_frames).astype(np.float32) / 32768.0

                    ################################################
                    # TRANSCRIBE
                    ################################################

                    segments, _ = self.whisper.transcribe(
                        audio,
                        beam_size=1,
                        vad_filter=True,
                        language="en",
                        condition_on_previous_text=False
                    )

                    text = " ".join([s.text for s in segments]).strip().lower()

                    if not text:
                        continue

                    self.get_logger().info(f"Command: '{text}'")

                    self.handle_command(text)

    ########################################################
    # COMMAND HANDLER
    ########################################################

    def handle_command(self, text):

        if "battery" in text:
            if self.voltage is None:
                self.speech_queue.put("Battery telemetry not available")
                return

            v = round(self.voltage, 2)
            self.speech_queue.put(f"My battery voltage is {v} volts")
            return

        if "time" in text:
            t = datetime.datetime.now().strftime("%I:%M %p")
            self.speech_queue.put(f"It is {t}")
            return

        if "hello" in text:
            self.speech_queue.put("Hello. I am Kathy.")
            return

        ####################################################
        # AI FALLBACK
        ####################################################

        threading.Thread(
            target=lambda: self.speech_queue.put(self.ask_ai(text)),
            daemon=True
        ).start()

    ########################################################
    # AI
    ########################################################

    def ask_ai(self, text):

        try:
            r = requests.post(
                "http://localhost:11434/api/generate",
                json={
                    "model": OLLAMA_MODEL,
                    "prompt": f"You are Kathy, a friendly mobile robot. Reply in one short sentence.\nUser: {text}\nKathy:",
                    "stream": False,
                    "options": {
                        "temperature": 0.2,
                        "num_predict": 20,
                        "top_k": 20,
                        "top_p": 0.9
                    }
                },
                timeout=8
            )

            data = r.json()
            response = data.get("response", "").strip()

            if "." in response:
                response = response.split(".")[0] + "."

            return response

        except Exception as e:
            self.get_logger().error(f"AI error: {e}")
            return "I am having trouble thinking right now."

    ########################################################
    # ROS
    ########################################################

    def voltage_callback(self, msg):

        self.voltage = msg.data

        if self.voltage is None:
            return

        v = self.voltage
        now = time.time()

        ##################################################
        # LOW BATTERY DETECT
        ##################################################

        if v < self.low_battery_threshold:

            # Only warn if not already triggered OR cooldown passed
            if (not self.low_battery_triggered) or (now - self.last_low_battery_time > self.low_battery_cooldown):

                self.get_logger().warn(f"LOW BATTERY: {v:.2f}V")

                self.speech_queue.put(f"Warning. Battery low. {v:.1f} volts.")

                self.low_battery_triggered = True
                self.last_low_battery_time = now

        ##################################################
        # RESET WHEN BATTERY RECOVERS
        ##################################################

        elif v > (self.low_battery_threshold + 0.3):

            self.low_battery_triggered = False

############################################################

def main(args=None):

    rclpy.init(args=args)

    node = KathiVoice()

    rclpy.spin(node)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()