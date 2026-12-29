### A. Completion
| System | Completed | Failed | Avg Latency |
|---|---|---|---|
| repopilot_d | 20/20 | 0 | 4.72s |
| repopilot_d_llm | 20/20 | 0 | 8.73s |
| gemini_direct | 20/20 | 0 | 4.57s |

### B. Orientation — end-to-end (Denominator 20)
| System | Entry | Run | Architecture | Framework |
|---|---|---|---|---|
| repopilot_d | 7/17 | 3/19 | 14/20 | 0/20 |
| repopilot_d_llm | 9/17 | 3/19 | 14/20 | 0/20 |
| gemini_direct | 9/17 | 1/19 | 16/20 | 1/20 |

### C. Conditional accuracy (Denominator = Completed runs)
| System | Entry | Run | Architecture | Framework |
|---|---|---|---|---|
| repopilot_d | 7/20 | 3/20 | 14/20 | 0/20 |
| repopilot_d_llm | 9/20 | 3/20 | 14/20 | 0/20 |
| gemini_direct | 9/20 | 1/20 | 16/20 | 1/20 |

### D. Reliability (Claim Level)
| System | Supported | Unsupported | Contradicted | Abstained | Unverifiable |
|---|---|---|---|---|---|
| repopilot_d | 22 | 2 | 12 | 14 | 6 |
| repopilot_d_llm | 21 | 5 | 10 | 5 | 15 |
| gemini_direct | 21 | 5 | 10 | 5 | 15 |

### E. Evidence attribution (EAA)
| System | EAA |
|---|---|
| repopilot_d | 9/14 (64.3%) |
| repopilot_d_llm | 8/14 (57.1%) |
| gemini_direct | 8/14 (57.1%) |
