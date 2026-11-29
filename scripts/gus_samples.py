"""See how Uncle Gus sounds, without sending anything to anyone.

    python3 -m scripts.gus_samples

Writes an invitation, a follow-up, a reply to a happy RSVP, a reply to a sad
decline (where he should drop the jokes) and a potluck nudge, for a made-up event.
"""
from gather import llm

FACTS = {"name": "Friendsgiving Potluck", "date": "Thursday 26 November 2026", "time": "6:00 PM",
         "location": "Helen's place, Lekki", "host_name": "Helen",
         "style": "warm and gracious, like a host pouring the first glass",
         "details": {"good to know": "Bring a dish to share. Dress comfy."}}


def show(title: str, text: str) -> None:
    print(f"\n===== {title} =====\n{text.strip()}")


def main() -> None:
    show("Invitation", llm.write_invitation(FACTS, "Tunde", None))
    show("Second follow-up", llm.write_followup(FACTS, "Tunde", 2))
    happy = "I'm coming with my sister! I'm vegetarian and I'll bring jollof rice. What time should we arrive?"
    show("Reply to a happy RSVP", llm.compose_reply(
        FACTS, "Tunde", llm.parse_guest_reply("Tunde", happy, FACTS["name"]), happy, [])["reply"])
    sad = "So sorry, I can't make it. My grandmother passed away last week and I'm travelling home."
    show("Reply to a sad decline (no jokes expected)", llm.compose_reply(
        FACTS, "Ada", llm.parse_guest_reply("Ada", sad, FACTS["name"]), sad, [])["reply"])
    show("Potluck nudge", llm.write_duplicate_nudge("Kofi", "jollof rice", "main",
                                                    ["jollof rice (Tunde)", "fried rice (Bisi)"], "dessert", FACTS["style"]))


if __name__ == "__main__":
    main()
