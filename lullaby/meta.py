"""Builds the YouTube title, description and tags for an episode."""
import random

STYLE_LABEL = {"musicbox": "Music Box", "bells": "Soft Bells", "harp": "Harp", "piano": "Felt Piano"}

TITLES = [
    "{dur} of Gentle {style} Lullabies for Babies",
    "Soft {style} Lullaby for Sleepy Toddlers | {dur}",
    "Calm Bedtime Music for Babies and Toddlers | {style}",
    "Sweet Dreams Lullaby Music for Babies | {dur}",
    "{style} Lullabies to Help Your Baby Sleep | {dur}",
    "{style} Lullaby Music for Newborns and Toddlers | {dur}",
    "Peaceful {style} Lullabies for Baby Bedtime | {dur}",
    "Quiet Night {style} Music for Sleepy Babies | {dur}",
    "Relaxing {style} Lullabies for Naps and Bedtime | {dur}",
]

DESCRIPTION = """Gentle {style_l} lullaby music for babies and toddlers. {dur} of slow, soft music for naps, bedtime and quiet play.

Tempo: {bpm} BPM. Key: {key}.

Please keep the volume low and the speaker well away from the crib.

About this music: it is composed by software, so every video has its own new melodies. No existing songs are used.

Made {date}.
"""


def build(info, minutes, date_str):
    rng = random.Random(info["seed"])
    style = STYLE_LABEL[info["style"]]
    dur = f"{minutes} Minute" + ("" if minutes == 1 else "s")
    title = rng.choice(TITLES).format(dur=dur, style=style)[:100]
    description = DESCRIPTION.format(
        style_l=style.lower(), dur=dur, bpm=info["bpm"], key=info["first_key"] + " major", date=date_str,
    )
    tags = [
        "lullaby", "baby sleep music", "toddler sleep music", "bedtime music",
        "calming music for babies", "relaxing baby music", style.lower() + " lullaby",
    ]
    return {"title": title, "description": description, "tags": tags}
