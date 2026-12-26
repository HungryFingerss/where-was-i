import re

# Did I clearly say yes? Code decides this, never the model, because a yes here changes many visits at once.
# Strict on purpose: every word has to be one of these. "Yes, but call it Tall Tree" or "yes?" is not a yes, and then
# nothing is changed. The price is that I sometimes have to say it again.

YES = {"yes", "yeah", "yep", "yup", "ya", "ok", "okay", "sure", "confirm", "confirmed", "correct", "go", "do"}
FINE_WITH_IT = {"please", "ahead", "it", "that", "that's", "thats", "is", "this", "right", "good", "fine", "perfect", "i",
                "rename", "change", "them", "all", "now", "and", "exactly"}


def clear_yes(text):
    words = re.findall(r"[^\W_]+(?:'[^\W_]+)?", str(text).casefold().replace("\u2019", "'"))
    return bool(words) and "?" not in str(text) and set(words) <= YES | FINE_WITH_IT and bool(set(words) & YES)
