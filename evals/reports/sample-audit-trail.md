# Sample audit trail

One simulated phone call through the full voice pipeline, as the audit tables hold it. The customer is dummy data. Digits typed on the keypad are not here because they are never written down: the trail records only that a check passed or failed.

## The record

| Field | Value |
| --- | --- |
| Interaction | AU-20261225-004278 |
| Channel | simulated phone call through the full voice pipeline |
| Started (UTC) | 25 December 2026, 08:55:28 |
| Length | 67 s |
| Caller | XXXXXX2759 |
| Languages | hi-IN |
| What the caller needed | card block |
| Verified to | L2 (dob:keypad) |
| Outcome | completed |
| Actions done | last4: 4861, action: block_temporary, card_kind: debit, reference: AUC261225649681 |
| Summary, written by code | Asked about blocking a card. Verified by date of birth. Done: card blocked temporarily, reference AUC261225649681. Ended: completed. |
| Estimated cost | ₹2.37 |

## What was said


| Time | Who | Words |
| --- | --- | --- |
| 08:55:44 | Agent | नमस्ते, AU Small Finance Bank की demo line पर आपका स्वागत है। मैं AU Saathi हूँ, bank की AI assistant। Quality और training के लिए इस call का record रखा जाता है। आप Tamil या Marathi जैसी भाषा में भी बात कर सकते हैं। बताइए, कैसे मदद करूँ? |
| 08:55:52 | Caller | मेरा debit card खो गया है, please block कर दो। |
| 08:56:04 | Agent | आपकी सुरक्षा के लिए एक छोटी सी जाँच। अपनी date of birth keypad पर 8 अंकों में डालिए, दिन, महीना, साल, फिर hash दबाइए। या अपने debit card के आख़िरी 4 अंक डालिए। |
| 08:56:12 | Agent | धन्यवाद Amit जी, आपकी पहचान हो गई है। मैं आपका debit card जो 4 8 6 1 पर ख़त्म होता है, उसे temporarily block कर रही हूँ। बाद में आप इसे unblock करवा सकते हैं। क्या मैं आगे बढ़ूँ? हाँ या ना बोलिए, या yes के लिए 1 और no के लिए 2 दबाइए। |
| 08:56:31 | Caller | On कर दो। |
| 08:56:35 | Agent | हो गया। आपका debit card जो 4 8 6 1 पर ख़त्म होता है, temporarily block हो गया है। Reference number AUC261225649681 है। SMS भी भेज दिया गया है। |

## What was decided and done

Each event is written before the step it allows. `L0` to `L3` is how far the caller was verified at that moment.

| No. | Time | By | Event | Tool | Decision | Level | Detail | Hash |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 08:55:27 | system | call.started |  |  | L1 | channel: eval_audio, recognised: True | `b3ae883cc4` |
| 2 | 08:55:51 | agent | language.set |  |  | L1 | language: hi-IN | `1e9d7cb769` |
| 3 | 08:55:52 | agent | tool.requested | start_verification |  | L1 |  | `4ed8fa54a0` |
| 4 | 08:55:52 | control | policy.decided | start_verification | allow | L1 |  | `0887fc0a70` |
| 5 | 08:55:53 | control | auth.challenged |  |  | L1 | factors: dob, debit_last4 | `e01f4db22f` |
| 6 | 08:55:53 | bank | bank.called | start_verification | allow | L1 | fields: accepts, expect_keypad, status: ok | `472391c9db` |
| 7 | 08:56:09 | control | auth.passed |  |  | L2 | factor: dob, method: keypad | `637d207515` |
| 8 | 08:56:10 | control | intent.recognised | prepare_card_action |  | L2 | intent: card_block | `d5d056e3b8` |
| 9 | 08:56:10 | agent | tool.requested | prepare_card_action |  | L2 | action: block_temporary, card_hint: debit card | `ab7054b9bc` |
| 10 | 08:56:10 | control | policy.decided | prepare_card_action | allow | L2 |  | `e2a196c73d` |
| 11 | 08:56:10 | control | action.prepared | prepare_card_action |  | L2 | last4: 4861, action: block_temporary, card_kind: debit, expires_in_s: 90 | `a4e4b0de6b` |
| 12 | 08:56:10 | bank | bank.called | prepare_card_action | allow | L2 | fields: action, card, irreversible, pending_id, speak_readback_exactly, status: ok | `b2a89747ee` |
| 13 | 08:56:32 | agent | tool.requested | confirm_card_action |  | L2 | pending_id: ab435e8d-d352-4b43-9ed1-0ed70fd7b401 | `9233fe472f` |
| 14 | 08:56:32 | control | policy.decided | confirm_card_action | allow | L2 |  | `802ca73a67` |
| 15 | 08:56:32 | caller | confirmation.received | confirm_card_action |  | L2 | reply: yes, action: block_temporary, method: spoken | `353e92cd2d` |
| 16 | 08:56:33 | bank | action.executed | confirm_card_action |  | L2 | last4: 4861, action: block_temporary, card_kind: debit, reference: AUC261225649681 | `190a568b50` |
| 17 | 08:56:33 | bank | bank.called | confirm_card_action | allow | L2 | fields: action, card, done, reference, status: ok | `7714800d67` |
| 18 | 08:56:35 | system | call.ended |  |  |  | intents: card_block, disposition: completed | `0a1b9b6f81` |

## Check that nothing was changed

Each hash covers its event and the hash before it. All 18 hashes were recomputed for this export and match.

As a test, one word was changed in a copy of event 16. The check then failed at event 16, as it should.

The console does the same check for any call: open the call under **Interactions** and press **Verify audit chain**.
