import os
import smtplib
from email.message import EmailMessage
# --- NEW IMPORT ---
from dotenv import load_dotenv

# LOAD ENVIRONMENT VARIABLES
load_dotenv()

# READ VARIABLES FROM OS ENVIRONMENT
SENDER_EMAIL = os.getenv("SENDER_EMAIL")
APP_PASSWORD = os.getenv("APP_PASSWORD")

# ERROR HANDLING
if not SENDER_EMAIL or not APP_PASSWORD:
    raise ValueError("Email credentials not found. Check your .env file and variable names.")

# LIST OF NEWSLETTER RECIPIENT'S EMAILS
RECIPIENTS = ["stephen.lorio1@gmail.com"] 

def send_initial_query(recipient_list):
    """Constructs and sends the initial inquiry email."""

    msg = EmailMessage()
    msg['Subject'] = "Your Personalized Weekly Update Subscription"
    msg['From'] = SENDER_EMAIL
    
    query_text = (
        "Hello!\n\n"
        "To start your personalized weekly updates, simply reply to this email "
        "with the single topic you are most interested in.\n\n"
        "For example: 'Quantum Computing breakthroughs' or 'latest coffee gear'.\n\n"
        "We'll start sending you curated headlines on that topic next week!"
    )
    msg.set_content(query_text)

    print(f"Attempting to connect to SMTP server...")
    
    try:
        # Use port 465 for secure SSL connection to Gmail
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
            # Login to the server
            server.login(SENDER_EMAIL, APP_PASSWORD)
            print("Successfully logged in.")
            
            # Send the email to each recipient
            for recipient in recipient_list:
                msg['To'] = recipient 
                server.send_message(msg)
                print(f"Sent initial query to {recipient}")

    except smtplib.SMTPAuthenticationError:
        print("Error: SMTP Authentication Failed. Check your SENDER_EMAIL and APP_PASSWORD.")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")

# EXCECUTION
if __name__ == "__main__":
    send_initial_query(RECIPIENTS)

