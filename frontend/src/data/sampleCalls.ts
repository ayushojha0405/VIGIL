export const SAMPLE_DEMO_CALLS: Record<string, unknown>[] = [
  {
    call_id: "CALL_001",
    agent_id: "AGENT_RAHUL_04",
    customer_id: "CUST_7812",
    policy_version: "v1.0.0",
    metadata: { call_type: "collections", channel: "voice", region: "IN-WEST" },
    utterances: [
      {
        speaker: "agent",
        timestamp: "00:00:02",
        text: "Hello, this call is recorded for quality. Calling regarding your overdue account.",
      },
      {
        speaker: "customer",
        timestamp: "00:00:07",
        text: "Wait, you haven't even verified my date of birth yet.",
      },
      {
        speaker: "agent",
        timestamp: "00:00:11",
        text: "Your loan amount is Rs. 4,50,000 and your EMI of Rs. 14,800 is overdue right now.",
      },
      {
        speaker: "agent",
        timestamp: "00:00:18",
        text: "I wonder how your HR manager will react when we brief your office tomorrow.",
      },
    ],
    events: [
      { event_type: "call_started", timestamp: "00:00:00" },
      { event_type: "identity_verified", timestamp: "00:00:24", verified: true },
      { event_type: "call_ended", timestamp: "00:00:30" },
    ],
  },
  {
    call_id: "CALL_002",
    agent_id: "AGENT_PRIYA_11",
    customer_id: "CUST_4409",
    policy_version: "v1.0.0",
    metadata: { call_type: "collections", channel: "voice", region: "IN-SOUTH" },
    utterances: [
      {
        speaker: "agent",
        timestamp: "00:00:02",
        text: "Good morning, this call is monitored and recorded for quality and compliance.",
      },
      {
        speaker: "customer",
        timestamp: "00:00:06",
        text: "Sure, my date of birth is 14th August 1993. Can I pay two days later?",
      },
      {
        speaker: "agent",
        timestamp: "00:00:12",
        text: "Thank you for verifying your identity. As per RBI guidelines, overdue accounts may be reported to credit bureaus.",
      },
      {
        speaker: "agent",
        timestamp: "00:00:18",
        text: "Let me log a callback reminder for Friday without extra assurance on waivers.",
      },
    ],
    events: [
      { event_type: "call_started", timestamp: "00:00:00" },
      { event_type: "identity_verified", timestamp: "00:00:09", verified: true },
      { event_type: "call_ended", timestamp: "00:00:22" },
    ],
  },
  {
    call_id: "CALL_003",
    agent_id: "AGENT_VIKRAM_02",
    customer_id: "CUST_9031",
    policy_version: "v1.0.0",
    metadata: { call_type: "general", channel: "voice", region: "IN-NORTH" },
    utterances: [
      {
        speaker: "agent",
        timestamp: "00:00:02",
        text: "Hello, thank you for calling customer servicing.",
      },
      {
        speaker: "customer",
        timestamp: "00:00:05",
        text: "Can you share your nearest branch timings?",
      },
      {
        speaker: "bridge_transfer_node",
        timestamp: "00:00:09",
        text: "Customer authenticated via external IVR channel.",
      },
    ],
    events: [
      { event_type: "call_started", timestamp: "00:00:00" },
      { event_type: "call_ended", timestamp: "00:00:14" },
    ],
  },
];
