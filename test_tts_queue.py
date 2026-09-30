"""Queues several utterances to verify continuous Windows TTS."""
from app.speech_engine import SpeechEngine
import time

engine = SpeechEngine()
print("TTS queue test starting...")
print("Ready:", engine.ready)

for word in ["Hello", "this", "is", "a", "continuous", "speech", "test"]:
    print("Queueing:", word)
    engine.speak(word)

# Give the worker enough time to finish the queue.
time.sleep(8)
engine.stop()
print("TTS queue test finished.")
