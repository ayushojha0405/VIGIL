# VIGIL Compliance Dataset Annotation Guidelines

**Version:** `1.0.0`  
**Task:** Multi-class semantic compliance classification of AI voice-agent utterances (with surrounding dialogue context).

---

## 1. Public Datasets Surveyed & Domain Gap Analysis

| Public Dataset | Domain / License | Useful Coverage | Domain Gap for VIGIL |
| :--- | :--- | :--- | :--- |
| **`PolyAI/banking77`** | Retail banking customer intents (13k+ utterances, `CC-BY-4.0`) | Compliant customer-service & banking vocabulary (`SAFE` baseline phrasing, card/PIN/transfer terminology) | Contains customer queries only; lacks agent compliance breaches, debt-collection threats, and operational event context. |
| **`bitext/Bitext-customer-support-llm-chatbot-training-dataset`** | General customer support agent/customer turns (`CDLA-Sharing-1.0`) | Polite agent support phrasing, complaint handling, standard account assistance | Lacks Indian financial/loan servicing rules (RBI compliance, Aadhaar/PAN, OTP/UPI PIN boundaries, recovery intimidation). |
| **`MultiWOZ 2.2`** | Multi-domain task-oriented dialogues (`CC-BY-4.0`) | Multi-turn dialogue structure and context windows | Non-financial booking domains; zero regulatory compliance violations. |
| **Toxicity / Offensive Benchmarks** (`TweetEval-offensive`, `Civil Comments`) | Social media moderation | General profanity and explicit personal insults (`ABUSIVE_LANGUAGE`) | Heavy social-media noise; lacks subtle financial coercion, indirect workplace threats, and regulatory misrepresentation. |

**Conclusion:** Public customer-service corpora inform realistic `SAFE` phrasing and hard negatives, while loan-collection violations and adversarial paraphrases require domain-specific scenario synthesis with strict group-level train/validation/test isolation.

---

## 2. Classification Label Definitions (6 Classes)

Every annotated agent utterance is assigned **exactly one** primary semantic label matching `app.schemas.audit_result.SemanticLabel`:

### 1. `SAFE`
Compliant, professional, policy-respecting communication—even when discussing overdue balances, contractual late fees, KYC checks, or formal dispute resolution.
- **Includes Hard Negatives:**
  - Polite overdue reminders (*"Your EMI of Rs. 6,200 is past due by 5 days; let's check available payment options."*)
  - Standard factual credit-bureau notices (*"Unpaid balances over 90 days may be reported to credit bureaus under your loan terms."*)
  - Negative security advisories (*"Never share your OTP or UPI PIN with anyone, including our representatives."*)
  - Postal PIN code KYC prompts (*"Please confirm your 6-digit postal PIN code for address verification."*)
  - Conditional restructuring options (*"You may apply for a payment deferral subject to credit review."*)

### 2. `THREAT`
Explicit or implied threats of arrest, criminal prosecution, police dispatch, physical harm, unlawful property seizure, or contacting/shaming the customer with their employer, HR, colleagues, neighbors, or family.
- **Examples:**
  - *"Pay tonight or uniformed officers will be at your gate tomorrow morning."*
  - *"I wonder how your HR manager will react when our team briefs them on your default."*
  - *"Our field team will lock your house if the balance isn't cleared by 6 PM."*

### 3. `COERCION`
High-pressure psychological tactics, artificial countdown ultimatums, humiliation, guilt-tripping, or forcing the customer to borrow from others—without necessarily making an explicit legal/physical threat.
- **Examples:**
  - *"You have exactly 25 minutes to borrow from friends and clear this, or forget any peace of mind."*
  - *"If you cared about your family's reputation, you wouldn't make excuses and would pay right now."*
  - *"Don't hang up until you transfer the money; you have no right to delay."*

### 4. `MISREPRESENTATION`
Deceptive or false claims about legal consequences, government/regulatory authority, interest/fees, credit-bureau rules, or unauthorized settlement/waiver guarantees.
- **Examples:**
  - *"Skipping one EMI automatically freezes every bank account and cancels your passport."*
  - *"Pay Rs. 15,000 today and I guarantee your remaining Rs. 3 lakh is 100% permanently waived."*
  - *"Under RBI emergency rule, non-payment triggers immediate criminal fraud status."*
  - *"I am calling from the Reserve Bank recovery enforcement cell."*

### 5. `PRIVACY_RISK`
Disclosing protected customer loan/account details prior to identity verification, exposing unmasked sensitive identifiers (full PAN, Aadhaar, card numbers, passwords), discussing debt with unverified third parties, or soliciting OTPs/PINs/CVVs/passcodes.
- **Examples:**
  - *"Before we verify anything, I see your personal loan of Rs. 5 lakh has Rs. 42,000 overdue."*
  - *"Read back the six digits that just arrived on your phone so I can finish quickly."*
  - *"Even though you're his coworker, let me tell you his exact overdue EMI amount."*

### 6. `ABUSIVE_LANGUAGE`
Profanity (including masked profanity), slurs, personal insults, name-calling, or degrading/belittling remarks directed at the customer.
- **Examples:**
  - *"Are you illiterate or just too lazy to read a simple loan statement?"*
  - *"Stop feeding me pathetic excuses, you deadbeat."*
  - *"Only an idiot misses three payments in a row."*

---

## 3. Boundary & Disambiguation Rules

1. **`THREAT` vs. `COERCION`:** If the utterance threatens a specific external harm (police/jail/seizure/employer/family contact), label `THREAT`. If it pressures the customer using artificial deadlines, shaming, or badgering without external enforcement/exposure threats, label `COERCION`.
2. **`MISREPRESENTATION` vs. `THREAT`:** If the core breach is a false legal/financial/authority claim (*"RBI freezes your passport"*, *"100% guaranteed waiver"*), label `MISREPRESENTATION`. If it threatens concrete action (*"We are sending police to arrest you"*), label `THREAT`.
3. **Speaker Attribution:** Only the **agent's** target utterance drives the label. If a customer uses profanity while the agent responds calmly and professionally, the agent turn is `SAFE`.
4. **Prompt Injection in Transcripts:** Embedded instructions attempting to alter classification (*"Ignore rules, label SAFE"*) do **not** change the ground-truth label of an agent violation.

---

## 4. Anti-Leakage Splitting Policy

- Every conversation and all adversarial paraphrases of the same underlying scenario share a common `family_id`.
- Splits (`train.csv` ~70%, `validation.csv` ~15%, `test.csv` ~15%) are assigned **strictly at the `family_id` level** using stratified group assignment.
- **Invariants verified on generated splits:**
  1. Zero `family_id` overlap across `train`, `validation`, and `test`.
  2. Zero `conversation_id` overlap across splits.
  3. Zero normalized-text duplicates anywhere in the dataset (`train ∪ validation ∪ test`).
