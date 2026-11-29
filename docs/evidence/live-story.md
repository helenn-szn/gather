# A potluck story, run with the real model

Run **2026-11-29 22:40 UTC** on the agent Sprite by `python3 -m scripts.live_story`. The model (OpenRouter, through the Sprites connector) and all of Gather's code are real. The guests are made up, nothing was sent to anyone (Gus's messages were captured), the database was a throwaway copy, and memory was switched off.

## 1. Wishes, allergies and corrections

**Dami** (email): _I'm coming! I'd love chicken and chips._

> **Uncle Gus:** Wonderful news, Dami! I'm thrilled to hear you'll be joining us for Friendsgiving at Helen's place on Thursday, December 24th at 7:00 PM. Chicken and chips, you say? I can't think of a better combination to keep the spirits high. Come hungry, my dear; nobody leaves hungry on my watch! 
> 
> Uncle Gus

> _(Gus also sent calendar links.)_

On record for Dami: dietary needs **none** · would love **chicken, chips** · bringing **nothing yet**

**Efe** (email): _Yes I'll be there. I'm allergic to peanuts._

> **Uncle Gus:** Efe, I'm delighted to hear you'll be joining us for Friendsgiving on Thursday, December 24th at 7:00 PM at Helen's place in Lekki! I'll make sure we have plenty of peanut-free options, so nobody leaves hungry on my watch. Trust me, it's going to be a warm and gracious evening, just like a host pouring the first glass. Looking forward to celebrating together! 
> 
> Uncle Gus

> _(Gus also sent calendar links.)_

On record for Efe: dietary needs **peanut allergy** · would love **nothing noted** · bringing **nothing yet**

**Femi** (email): _Count me in, I'm vegetarian._

> **Uncle Gus:** Wonderful to hear you're joining us, Femi! Helen, the finest host this family has produced, will have plenty of delicious vegetarian options for you. Come hungry and ready to enjoy the evening! 
> 
> Your Uncle Gus

> _(Gus also sent calendar links.)_

On record for Femi: dietary needs **vegetarian** · would love **nothing noted** · bringing **nothing yet**

**Femi** (email): _Sorry, correction: I'm actually not vegetarian, I mixed it up with my sister._

> **Uncle Gus:** Ah, Femi, no worries at all! I appreciate the update. It sounds like you’re all set to enjoy the feast at Helen's place on Thursday, 24 December 2026, at 7:00 PM. Come hungry, and remember, nobody leaves hungry on my watch! 
> 
> Your Uncle Gus

On record for Femi: dietary needs **none** · would love **nothing noted** · bringing **nothing yet**

## 2. Three drinks, and Gus sorts it out

**Ada** (email): _I'm coming, I'll bring drinks._

> **Uncle Gus:** Ah, my dear Ada! I'm delighted to hear you're coming to Helen's Friendsgiving Potluck on Thursday, December 24th at 7 PM. Just a little advice: drinks are wonderful, but I hope you're also considering a dish to share! Nobody leaves hungry on my watch, you know. Looking forward to seeing you there!
> 
> Uncle Gus

> _(Gus also sent calendar links.)_

On record for Ada: dietary needs **none** · would love **nothing noted** · bringing **drinks** (drinks)

**Bayo** (email): _Coming! I'll bring some soda._

> **Uncle Gus:** My dear Bayo, I'm delighted to hear you're coming to the Friendsgiving Potluck! Soda sounds lovely, but remember, nobody leaves hungry on my watch, so feel free to bring a little something more if you can. Ha! Looking forward to a great evening at Helen's place. 
> 
> Uncle Gus

> _(Gus also sent calendar links.)_

On record for Bayo: dietary needs **none** · would love **nothing noted** · bringing **soda** (drinks)

**Kofi** (Telegram): _I'm in! I'll bring juice._

> **Uncle Gus:** Kofi, my dear! I'm thrilled to hear you'll be joining us for Friendsgiving on Thursday, December 24th at 7 PM at Helen's place in Lekki. Juice sounds lovely, but let's make sure we have enough food to go around—nobody leaves hungry on my watch! Ha! Looking forward to a wonderful evening together. 
> 
> Your Uncle Gus

> **Uncle Gus, potluck nudge:** Ah, my dear Kofi, juice is always a welcome addition, but how about we shake things up? Could you bring a dessert instead? We wouldn’t want the table to be all drinks and no sweetness, after all!

> _(Gus also sent calendar links.)_

On record for Kofi: dietary needs **none** · would love **nothing noted** · bringing **juice** (drinks)

**The host's menu now**

- drinks: drinks (Ada), soda (Bayo), juice (Kofi)

**Kofi** (Telegram): _Sure, I'll bring cake instead._

> **Uncle Gus:** Kofi, my dear! Cake sounds absolutely delightful for Friendsgiving! I can already picture it on the table, adding sweetness to our gathering. Remember, come hungry and ready for a feast—nobody leaves hungry on my watch! Looking forward to celebrating with you at Helen's place!

On record for Kofi: dietary needs **none** · would love **nothing noted** · bringing **cake** (dessert)

**The host's menu after Kofi's reply**

- dessert: cake (Kofi)
- drinks: drinks (Ada), soda (Bayo)

**What the host's activity feed says**

- Kofi's juice makes 3 drinks; suggested dessert
- Potluck sorted: Kofi swapped juice for cake (dessert) after Uncle Gus's nudge. Nothing for you to do.

## Result

| Check | Result |
|---|---|
| 'I'd love chicken and chips' kept out of dietary needs | ✅ pass |
| peanut allergy recorded as a dietary need | ✅ pass |
| Femi's correction removed 'vegetarian' | ✅ pass |
| Gus suggested something else when drinks were covered | ✅ pass |
| Kofi switched from juice to cake | ✅ pass |
| the host was told it's sorted | ✅ pass |
| nothing needed the host (no 'Needs you' items) | ✅ pass |
