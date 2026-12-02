class IncidentMLException(RuntimeError):
    def __init__(self, stage, error):
        self.stage = stage
        super().__init__(f"Incident ML {stage} failed: {error}")
