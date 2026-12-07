import os

# Tests must not depend on a developer's local .env. Demo rules stay off unless a
# test asks for them explicitly. Set before the app imports and loads .env.
os.environ["DEMO_RULES"] = "0"
