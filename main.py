import os
import smtplib
import sqlite3
import imaplib
from email_reply_parser import EmailReplyParser
from email import message_from_bytes
from email.message import EmailMessage
from dotenv import load_dotenv

# LOAD ENVIRONMENT VARIABLES
load_dotenv()

# READ VARIABLES FROM OS ENVIRONMENT
SENDER_EMAIL = os.getenv("SENDER_EMAIL")
APP_PASSWORD = os.getenv("APP_PASSWORD")

DATABASE_NAME = 'subscriptions.db'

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

# SETUP DATABASE
def setup_database():
    """Connects to the database and ensures the subscriptions table exists."""
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_NAME)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS subscriptions (
                email_address TEXT UNIQUE,
                topic TEXT
            )
        """)
        conn.commit()
        print("Database setup complete.")
        return conn
    except sqlite3.Error as e:
        print(f"Database error: {e}")
        if conn:
            conn.close()
        return None


# IMAP PROCESSING FUNCTION
def process_replies(db_conn):
    """Connects to IMAP, reads unread emails, parses the reply, and saves to DB."""
    try:
        with imaplib.IMAP4_SSL('imap.gmail.com', 993) as server:
            server.login(SENDER_EMAIL, APP_PASSWORD)
            server.select('inbox')
            
            SEARCH_CRITERIA = '(UNSEEN SUBJECT "Your Personalized Weekly Update Subscription")'
            status, email_ids = server.search(None, SEARCH_CRITERIA)
            
            if status != 'OK' or not email_ids[0]:
                print("No new unread replies to process.")
                return

            print(f"Found {len(email_ids[0].split())} unread email(s) to process.")
            
            for email_id in email_ids[0].split():
                status, msg_data = server.fetch(email_id, '(RFC822)')
                if status != 'OK': continue
                
                raw_email = msg_data[0][1]
                msg = message_from_bytes(raw_email)
                
                # Extract sender's email
                sender_email_full = msg['From']
                sender_email = sender_email_full.split('<')[-1].split('>')[0].strip()
                
                # Extract plain text body
                email_body = ""
                if msg.is_multipart():
                    for part in msg.walk():
                        ctype = part.get_content_type()
                        cdisp = str(part.get('Content-Disposition'))
                        if ctype == 'text/plain' and 'attachment' not in cdisp:
                            email_body = part.get_payload(decode=True).decode()
                            break
                else:
                    email_body = msg.get_payload(decode=True).decode()
                
                # Parse the clean reply text
                topic = EmailReplyParser.parse_reply(email_body).strip()
                
                if topic:
                    # Save to database using INSERT OR IGNORE
                    cursor = db_conn.cursor()
                    try:
                        cursor.execute("INSERT OR IGNORE INTO subscriptions (email_address, topic) VALUES (?, ?)", 
                                       (sender_email, topic))
                        db_conn.commit()
                        print(f"\n✅ Subscribed {sender_email} with topic: '{topic}'")
                    except sqlite3.IntegrityError:
                        print(f"\nSkipping {sender_email}: Already subscribed.")
                    
                # Mark email as read
                server.store(email_id, '+FLAGS', '\\Seen')
                print(f"Processed and marked email {email_id.decode()} as read.")

    except Exception as e:
        print(f"An error occurred during reply processing: {e}")

# EXECUTION
if __name__ == "__main__":
    # 1. Setup the database connection
    conn = setup_database()
    
    if conn:
        # 2. Process all incoming replies (THIS IS THE LINE YOU NEEDED TO COMPLETE)
        process_replies(conn) 
        
        # 3. Close the database connection when done
        conn.close()