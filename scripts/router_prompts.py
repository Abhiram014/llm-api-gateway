"""Labelled prompts for the router: is each one easy (cheap model is fine) or hard (needs the strong model)?

MAIN is used while writing the router's rules. HELD_OUT is only for the final check,
so we can tell whether the rules work on prompts they weren't tuned on.
"""

EASY = "easy"
HARD = "hard"

MAIN = [
    # Easy: greetings, simple facts, short definitions, small rewrites
    ("Hi! How are you today?", EASY),
    ("What is the capital of Japan?", EASY),
    ("Translate 'good morning' into Spanish.", EASY),
    ("What does HTTP stand for?", EASY),
    ("Give me a synonym for 'happy'.", EASY),
    ("Is a tomato a fruit or a vegetable?", EASY),
    ("What is Python?", EASY),
    ("How many days are in a leap year?", EASY),
    ("Fix the spelling: 'I recieved the pakage yesterday and it was definately damaged.'", EASY),
    ("Explain like I'm 5 what a cloud is.", EASY),
    ("What's 15% of 200?", EASY),
    ("Suggest a name for a golden retriever puppy.", EASY),
    ("Who wrote Romeo and Juliet?", EASY),
    ("Convert 5 kilometers to miles.", EASY),
    ("What is the opposite of 'ancient'?", EASY),
    (
        "Summarize in one sentence: The meeting moved from Monday to Wednesday because the room was booked.",
        EASY,
    ),
    ("Say thank you to my team in a short, friendly message.", EASY),
    ("What time zone is New York in?", EASY),
    ("What is a noun?", EASY),
    ("Make this sound more polite: 'Send me the file now.'", EASY),
    # Hard: code, multi-step reasoning or math, trade-offs, long structured writing
    ("Write a Python function that returns the longest palindromic substring of a string.", HARD),
    ("Prove that the square root of 2 is irrational.", HARD),
    (
        "Why does this code raise IndexError?\nfor i in range(len(items) + 1):\n    print(items[i])",
        HARD,
    ),
    ("Compare PostgreSQL and MongoDB for a payments system and recommend one, with reasons.", HARD),
    (
        "A train leaves at 3 pm going 60 mph and another leaves the same station at 4 pm going 80 mph. When does the second catch up?",
        HARD,
    ),
    (
        "Design a database schema for a library system with members, books, loans and late fees.",
        HARD,
    ),
    ("Write a 500-word essay on the causes of the 2008 financial crisis.", HARD),
    (
        "Refactor this function to be faster and explain each change: def f(n): return [x for x in range(n) if all(x % d for d in range(2, x))]",
        HARD,
    ),
    (
        "Explain step by step how TCP's three-way handshake works and what happens if the final ACK is lost.",
        HARD,
    ),
    (
        "I have $10,000, a 5-year horizon and medium risk tolerance. Walk through the trade-offs between index funds and bonds.",
        HARD,
    ),
    ("Write a SQL query that finds each customer's second most recent order.", HARD),
    ("Plan a 3-day itinerary in Rome for a family with two kids, with a budget per day.", HARD),
    (
        "What is the time complexity of quicksort in the worst case, and how does choosing a random pivot change the expected case? Explain why.",
        HARD,
    ),
    (
        "Debug: my React component re-renders forever when I call setState inside useEffect. Why, and how do I fix it?",
        HARD,
    ),
    ("Solve for x: 3x^2 - 12x + 9 = 0, showing your work.", HARD),
    (
        "Write a bash script that backs up a folder every night and deletes backups older than 7 days.",
        HARD,
    ),
    ("Analyze the pros and cons of microservices versus a monolith for a 5-person startup.", HARD),
    (
        "Translate this paragraph into formal French and keep the legal meaning exact: 'The tenant shall not sublet the premises without prior written consent of the landlord.'",
        HARD,
    ),
    ("Explain why the sky is blue, including Rayleigh scattering and why sunsets are red.", HARD),
    ("Create a study plan to learn machine learning in 3 months, week by week.", HARD),
]

HELD_OUT = [
    ("Good evening!", EASY),
    ("What is the boiling point of water in Celsius?", EASY),
    ("Translate 'thank you very much' into German.", EASY),
    ("What does CPU stand for?", EASY),
    ("Give me three words that rhyme with 'cat'.", EASY),
    ("What year did World War II end?", EASY),
    ("Rewrite in plain English: 'Please be advised that the office will be closed.'", EASY),
    ("What is JavaScript?", EASY),
    ("How many centimeters are in a meter?", EASY),
    ("Recommend a good name for a coffee shop.", EASY),
    ("Implement a thread-safe LRU cache in Java.", HARD),
    ("Show that there are infinitely many prime numbers.", HARD),
    (
        "My Docker container exits immediately with code 137. What are the likely causes and how do I investigate each?",
        HARD,
    ),
    (
        "Compare REST and GraphQL for a mobile app with poor network connections, and recommend one.",
        HARD,
    ),
    (
        "If 5 machines make 5 widgets in 5 minutes, how long do 100 machines take to make 100 widgets? Explain.",
        HARD,
    ),
    ("Write a detailed project proposal for a campus food-waste reduction app.", HARD),
    (
        "Explain how a hash map handles collisions and the trade-offs between chaining and open addressing.",
        HARD,
    ),
    (
        "Write unit tests in pytest for a function that validates email addresses, covering edge cases.",
        HARD,
    ),
    ("Outline a marketing strategy for launching a budget fitness app in India.", HARD),
    (
        "Why might a neural network's training loss go down while validation loss goes up, and what can I do about it?",
        HARD,
    ),
]
