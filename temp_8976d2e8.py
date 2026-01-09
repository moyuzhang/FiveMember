def update_from_json(self, json_data: dict):
    for key, value in json_data.items():
        if hasattr(self, f"set{key.capitalize()}"):
            getattr(self, f"set{key.capitalize()}")(value)