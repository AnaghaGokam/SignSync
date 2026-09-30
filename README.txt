ISL Communication Assistant — Stage 3 Integration

This stage connects the Aurora single-window UI to the existing live recognition stack and includes the sentence layer from the previous stage.

1. BACK UP YOUR CURRENT PROJECT FOLDER.

2. Copy this package's main.py over your project main.py.

3. Copy these Stage 3 app files into your project app folder, replacing same-named files:
   config.py
   ui.py
   progress.py
   learning.py
   gamification.py
   air_touch.py
   translator.py
   sentence_assembly.py

4. KEEP YOUR WORKING RECOGNITION CORE:
   app/camera.py
   app/speech_engine.py
   root hand_features.py
   root hand_tracker.py
   models/sign_model.joblib
   hand_landmarker.task
   data/phrases.json

5. RUN from the project folder with (isl_env) active:
   python verify_stage3.py
   python main.py

WHAT SHOULD HAPPEN
- The app opens as one Aurora-style window.
- Dashboard is the default page.
- Sign → Speech starts your existing camera pipeline.
- Accepted signs are displayed continuously and sent to the existing SpeechEngine.
- Natural sentence output is assembled from data/phrases.json.
- Learn Signs, Challenges, Emergency and Settings stay inside the same window.

IMPORTANT
This package deliberately does not replace camera.py, hand_tracker.py, hand_features.py or the trained model. Those remain the working recognition core.
