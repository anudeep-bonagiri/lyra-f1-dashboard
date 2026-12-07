import time

class CarSimulator:
    def __init__(self, telemetry, speed=2.0):
        self.telemetry = telemetry
        self.index = 0
        self.speed = speed
        self.pitting = False
        self.completed_pit = False

    def get_next_position(self):
        if self.index >= len(self.telemetry):
            return None
        row = self.telemetry.iloc[self.index]
        self.index += int(self.speed)
        return row['X'], row['Y'], row['Distance']

    def enter_pit(self):
        self.pitting = True
        self.completed_pit = False

    def complete_pit(self):
        self.pitting = False
        self.completed_pit = True
