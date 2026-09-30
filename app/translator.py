from .sentence_assembly import SentenceAssembler


class TranslatorEngine:
    """
    Connects the live camera recognizer to sentence assembly and TTS.

    Continuous voice behavior:
      accepted sign -> queue that word immediately
      template completion -> update the natural sentence on screen

    We intentionally do NOT speak the assembled sentence automatically,
    because doing both would cause duplicate speech (I, NEED, WATER, then
    "I need water"). The user can explicitly press Speak Sentence.
    """

    def __init__(self, camera_pipeline, speech_engine, phrases_path=None):
        self.camera_pipeline = camera_pipeline
        self.speech_engine = speech_engine
        self.assembler = SentenceAssembler(phrases_path)
        self.last_sentence = ""
        self.last_emergency = False

    def process(self):
        result = self.camera_pipeline.process()

        accepted = result.get("accepted_word")
        if accepted:
            assembled = self.assembler.add_sign(accepted)
            emergency_event = bool(assembled["emergency"])
            self.last_emergency = emergency_event

            # Continuous speech: queue normal accepted signs. Emergency text
            # is spoken once by the UI event handler, not once per frame.
            if not emergency_event:
                self.speech_engine.speak(accepted)

            if assembled["sentence"]:
                self.last_sentence = assembled["sentence"]

            result["raw_words"] = assembled["raw"]
            result["sentence"] = self.last_sentence or None
            result["emergency"] = emergency_event
        else:
            result["raw_words"] = self.assembler.raw_text()
            result["sentence"] = self.last_sentence or None
            # Do not repeat an emergency event on every camera frame.
            result["emergency"] = False

        return result

    def reset_sentence(self):
        self.assembler.reset()
        self.last_sentence = ""
        self.last_emergency = False

    def speak_sentence(self):
        text = self.last_sentence or self.assembler.raw_text()
        if text:
            self.speech_engine.speak(text)
