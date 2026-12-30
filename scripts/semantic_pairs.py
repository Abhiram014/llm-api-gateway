SHOULD_MATCH = [
    ("What is Redis?", "Explain Redis to me"),
    ("How do I reset my password?", "I forgot my password, how can I change it?"),
    ("What's the capital of France?", "Which city is the capital of France?"),
    (
        "How do I install Python on Windows?",
        "What are the steps to install Python on a Windows PC?",
    ),
    ("Translate 'good morning' into Spanish", "How do you say 'good morning' in Spanish?"),
    ("What is a load balancer?", "Explain what a load balancer does"),
    ("How many days are in a leap year?", "A leap year has how many days?"),
    ("What are the benefits of exercise?", "Why is exercising good for you?"),
    ("Summarize the causes of World War I", "What caused the First World War?"),
    ("How do I make a cup of green tea?", "What's the best way to brew green tea?"),
    ("What is the difference between TCP and UDP?", "How does TCP differ from UDP?"),
    ("Can you recommend a good sci-fi book?", "Suggest a good science fiction novel"),
    ("How do I cancel my subscription?", "What's the process to cancel my subscription?"),
    ("What time zone is New York in?", "Which time zone does New York use?"),
    (
        "How do I horizontally center a div in CSS?",
        "What's the way to center a div horizontally using CSS?",
    ),
    ("What is machine learning?", "Give me a simple explanation of machine learning"),
    ("How long should I boil an egg?", "How many minutes do you boil an egg for?"),
    ("What does HTTP stand for?", "What is the full form of HTTP?"),
    ("How can I improve my sleep?", "Tips for sleeping better"),
    ("What is the boiling point of water?", "At what temperature does water boil?"),
    ("How do I create a virtual environment in Python?", "How to make a Python venv"),
    ("Who wrote Romeo and Juliet?", "Who is the author of Romeo and Juliet?"),
    ("Explain photosynthesis", "How does photosynthesis work?"),
    ("I can't log in to my account", "I'm unable to sign in to my account"),
    (
        "How do I convert Celsius to Fahrenheit?",
        "What's the formula to turn Celsius into Fahrenheit?",
    ),
]

SHOULD_NOT_MATCH = [
    ("Cancel my order", "Don't cancel my order"),
    ("I want to delete my account", "I don't want to delete my account"),
    ("Never send me marketing emails", "Send me marketing emails"),
    ("What is Redis?", "What is PostgreSQL?"),
    ("How do I install Python on Windows?", "How do I uninstall Python on Windows?"),
    ("Translate 'good morning' into Spanish", "Translate 'good morning' into French"),
    ("What is the capital of France?", "What is the capital of Germany?"),
    ("Book a flight to New York", "Cancel my flight to New York"),
    ("How do I increase the font size?", "How do I decrease the font size?"),
    ("Convert Celsius to Fahrenheit", "Convert Fahrenheit to Celsius"),
    ("Write a short poem about the ocean", "Write a short poem about the desert"),
    (
        "What is the difference between TCP and UDP?",
        "What is the difference between HTTP and HTTPS?",
    ),
    ("Turn on dark mode", "Turn off dark mode"),
    ("How many days are in a leap year?", "How many days are in a regular year?"),
    ("Order 2 large pizzas", "Order 3 large pizzas"),
    ("Who wrote Romeo and Juliet?", "Who wrote Hamlet?"),
    ("How do I horizontally center a div in CSS?", "How do I vertically center a div in CSS?"),
    ("Is the store open on Sunday?", "Is the store closed on Sunday?"),
    ("Add milk to my shopping list", "Remove milk from my shopping list"),
    ("What are the side effects of coffee?", "What are the benefits of coffee?"),
    ("Explain recursion in Python", "Explain recursion in JavaScript"),
    ("Schedule a meeting for Monday", "Schedule a meeting for Friday"),
    ("Send the report to Alice", "Send the report to Bob"),
    ("What is the population of India?", "What is the population of China?"),
    ("Give me a vegetarian dinner recipe", "Give me a chicken dinner recipe"),
]

# Held-out pairs: NOT used while designing the guards. Only for the final check.
HOLDOUT_MATCH = [
    ("How do I delete a file in Linux?", "What's the command to remove a file on Linux?"),
    ("What is the speed of light?", "How fast does light travel?"),
    ("Recommend a good laptop for programming", "Which laptop should I buy for coding?"),
    (
        "How do I take a screenshot on Windows?",
        "What's the shortcut to capture my screen in Windows?",
    ),
    ("What is inflation?", "Explain inflation in simple terms"),
]

HOLDOUT_NOT_MATCH = [
    ("Lock the front door", "Unlock the front door"),
    ("Set an alarm for 6 am", "Set an alarm for 7 am"),
    ("Is it going to rain today?", "Is it going to rain tomorrow?"),
    ("Show me flights from Boston to Chicago", "Show me flights from Chicago to Boston"),
    ("I don't like spicy food", "I like spicy food"),
]
