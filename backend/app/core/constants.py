"""Standard reference data seeded for programmes and pickers."""

NBA_STANDARD_POS: list[dict[str, str]] = [
    {
        "code": "PO1",
        "title": "Engineering knowledge",
        "description": (
            "Apply the knowledge of mathematics, science, engineering fundamentals, and an "
            "engineering specialization to the solution of complex engineering problems."
        ),
    },
    {
        "code": "PO2",
        "title": "Problem analysis",
        "description": (
            "Identify, formulate, review research literature, and analyze complex engineering "
            "problems reaching substantiated conclusions."
        ),
    },
    {
        "code": "PO3",
        "title": "Design/development of solutions",
        "description": (
            "Design solutions for complex engineering problems and design system components or "
            "processes that meet specified needs."
        ),
    },
    {
        "code": "PO4",
        "title": "Conduct investigations of complex problems",
        "description": (
            "Use research-based knowledge and methods including design of experiments, analysis "
            "and interpretation of data, and synthesis of information."
        ),
    },
    {
        "code": "PO5",
        "title": "Modern tool usage",
        "description": (
            "Create, select, and apply appropriate techniques, resources, and modern engineering "
            "and IT tools with an understanding of the limitations."
        ),
    },
    {
        "code": "PO6",
        "title": "The engineer and society",
        "description": (
            "Apply reasoning informed by contextual knowledge to assess societal, health, safety, "
            "legal and cultural issues."
        ),
    },
    {
        "code": "PO7",
        "title": "Environment and sustainability",
        "description": (
            "Understand the impact of professional engineering solutions in societal and "
            "environmental contexts, and demonstrate knowledge of sustainable development."
        ),
    },
    {
        "code": "PO8",
        "title": "Ethics",
        "description": (
            "Apply ethical principles and commit to professional ethics and responsibilities and "
            "norms of engineering practice."
        ),
    },
    {
        "code": "PO9",
        "title": "Individual and team work",
        "description": (
            "Function effectively as an individual, and as a member or leader in diverse teams "
            "and in multidisciplinary settings."
        ),
    },
    {
        "code": "PO10",
        "title": "Communication",
        "description": (
            "Communicate effectively on complex engineering activities with the engineering "
            "community and society at large."
        ),
    },
    {
        "code": "PO11",
        "title": "Project management and finance",
        "description": (
            "Demonstrate knowledge and understanding of engineering and management principles and "
            "apply these to manage projects in multidisciplinary environments."
        ),
    },
    {
        "code": "PO12",
        "title": "Life-long learning",
        "description": (
            "Recognize the need for, and have the preparation and ability to engage in "
            "independent and life-long learning."
        ),
    },
]

BLOOMS_LEVELS: list[dict] = [
    {
        "level": 1,
        "name": "Remember",
        "verbs": ["define", "list", "state", "recall", "identify", "name"],
    },
    {
        "level": 2,
        "name": "Understand",
        "verbs": ["explain", "describe", "summarize", "classify", "illustrate", "interpret"],
    },
    {
        "level": 3,
        "name": "Apply",
        "verbs": ["apply", "solve", "implement", "use", "demonstrate", "compute", "write"],
    },
    {
        "level": 4,
        "name": "Analyze",
        "verbs": ["analyze", "compare", "contrast", "differentiate", "examine", "investigate"],
    },
    {
        "level": 5,
        "name": "Evaluate",
        "verbs": ["evaluate", "justify", "critique", "assess", "defend", "select"],
    },
    {
        "level": 6,
        "name": "Create",
        "verbs": ["design", "create", "develop", "formulate", "construct", "build"],
    },
]
