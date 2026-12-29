### A. Completion
| System | Completed | Failed | Avg Latency |
|---|---|---|---|
| repopilot_d | 22/22 | 0 | 20.42s |
| repopilot_d_llm | 21/22 | 1 | 25.89s |
| gemini_direct | 22/22 | 0 | 4.64s |

### B. Orientation — end-to-end (Denominator 22)
| System | Entry | Run | Architecture | Framework |
|---|---|---|---|---|
| repopilot_d | 11/22 | 2/22 | 17/22 | 5/22 |
| repopilot_d_llm | 11/21 | 3/21 | 14/21 | 4/21 |
| gemini_direct | 11/22 | 3/22 | 19/22 | 3/22 |

### C. Conditional accuracy (Denominator = Completed runs)
| System | Entry | Run | Architecture | Framework |
|---|---|---|---|---|
| repopilot_d | 11/22 | 2/22 | 17/22 | 5/22 |
| repopilot_d_llm | 11/21 | 3/21 | 14/21 | 4/21 |
| gemini_direct | 11/22 | 3/22 | 19/22 | 3/22 |

### D. Reliability (Claim Level)
| System | Supported | Unsupported | Contradicted | Abstained | Unverifiable |
|---|---|---|---|---|---|
| repopilot_d | 25 | 5 | 17 | 14 | 5 |
| repopilot_d_llm | 23 | 5 | 17 | 5 | 13 |
| gemini_direct | 27 | 6 | 13 | 6 | 14 |

### E. Evidence attribution (EAA)
| System | EAA |
|---|---|
| repopilot_d | 7/17 (41.2%) |
| repopilot_d_llm | 8/16 (50.0%) |
| gemini_direct | 8/16 (50.0%) |
