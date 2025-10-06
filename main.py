from datetime import date
import os
import smtplib
import sqlite3
import imaplib
import requests
from email_reply_parser import EmailReplyParser
from email import message_from_bytes
from email.message import EmailMessage
from dotenv import load_dotenv

# LOAD ENVIRONMENT VARIABLES
load_dotenv()

# READ VARIABLES FROM OS ENVIRONMENT
NEWS_API_KEY = os.environ.get("NEWS_API_KEY")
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
            
            # Search for ALL unread emails
            today = date.today().strftime("%d-%b-%Y")
            SEARCH_CRITERIA = f'(UNSEEN SINCE "{today}")'
            status, email_ids = server.search(None, SEARCH_CRITERIA)
            
            if status != 'OK' or not email_ids[0]:
                print("No new unread replies to process.")
                return

            email_id_list = email_ids[0].split()
            print(f"Found {len(email_id_list)} unread email(s) to process.")
            
            for email_id in email_id_list:
                status, msg_data = server.fetch(email_id, '(RFC822)')
                if status != 'OK': continue
                
                raw_email = msg_data[0][1]
                msg = message_from_bytes(raw_email)
                
                # Extract sender's email
                sender_email_full = msg['From']
                sender_email = sender_email_full.split('<')[-1].split('>')[0].strip()
                
                # Extract plain text body and parse the clean reply text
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
                
                topic = EmailReplyParser.parse_reply(email_body).strip()
                
                MAX_TOPIC_LENGTH = 50 # A topic should be short
                if topic and len(topic) < MAX_TOPIC_LENGTH and not topic.startswith('='):
                    cursor = db_conn.cursor()
                    
                    # 1. Attempt to update the existing subscription
                    cursor.execute("UPDATE subscriptions SET topic = ? WHERE email_address = ?", 
                                   (topic, sender_email))
                                   
                    if cursor.rowcount == 0:
                        # 2. If no row was updated, insert a new subscription
                        cursor.execute("INSERT INTO subscriptions (email_address, topic) VALUES (?, ?)", 
                                       (sender_email, topic))
                        
                        # 3. If a NEW row was inserted, send the welcome email
                        if cursor.rowcount > 0:
                            print(f"\n✅ New subscriber added: {sender_email} with topic: '{topic}'")
                            send_welcome_email(sender_email, db_conn) 
                        
                    else:
                        print(f"\n🔄 Topic updated for {sender_email} to: '{topic}'")

                    db_conn.commit()
                else:
                    print(f"Skipping email from {sender_email}: Could not extract a valid topic.")
                    
                # Mark email as read regardless of whether a topic was extracted
                server.store(email_id, '+FLAGS', '\\Seen')
                print(f"Processed email {email_id.decode()} and marked as read.")

    except Exception as e:
        print(f"An error occurred during reply processing: {e}")

# SUBSCRIPTION RETRIEVAL
def get_all_subscriptions(db_conn):
    cursor = db_conn.cursor()
    
    cursor.execute(
        'SELECT email_address, topic FROM subscriptions'
    )

    subscriptions = cursor.fetchall()

    return subscriptions

# CONTENT GENERATION
def generate_news_content(topic, num_results=5):
    """Fetches dynamic news headlines using the NewsData.io API."""
    
    # 1. Define the API endpoint and parameters for NEWSDATA.IO
    url = 'https://newsdata.io/api/1/news' # <--- CORRECT URL
    params = {
        'apikey': NEWS_API_KEY,  # NewsData.io uses 'apikey' (lowercase)
        'q': topic,
        'language': 'en',
        'size': num_results,     # Limit the number of results
    }

    news_items = []
    
    try:
        # 2. Make the API request
        response = requests.get(url, params=params)
        response.raise_for_status() # Raise an HTTPError for bad responses
        data = response.json()
        
        # 3. Process the structured results
        if data.get('status') == 'success' and data.get('results'): # Correct keys for NewsData.io
            for article in data['results']:
                # Safely extract title and URL
                title = article.get('title', 'No Title Available')
                url = article.get('link', '#') # NewsData.io uses 'link' for the URL
                
                # Format the output for the email
                news_item = f"- **{title}**\n  (Source: {url})\n"
                news_items.append(news_item)
        else:
            # Fallback if the API returns no articles
            news_items.append(f"No recent news found for '{topic}'. Try a different topic!")

    except requests.exceptions.HTTPError as e:
        print(f"API HTTP Error for '{topic}': {e}")
        news_items.append(f"Error connecting to news source: {e.response.status_code}. Is your API Key correct?")
    except Exception as e:
        print(f"General Error generating content for '{topic}': {e}")
        news_items.append(f"An unknown error occurred while fetching news.")

    # 4. Return the formatted content string
    content_header = f"Top {len(news_items)} search results:\n"
    return content_header + "\n".join(news_items)

# WELCOME EMAIL TO NEW SUBSCRIBERS
def send_welcome_email(email_address, db_conn):
    """Sends a one-time welcome email prompting the user to select a topic."""
    
    # Check if the user is already in the database
    cursor = db_conn.cursor()
    cursor.execute("SELECT topic FROM subscriptions WHERE email_address=?", (email_address,))
    
    # If they are not in the database (or topic is generic), skip the welcome email
    if not cursor.fetchone():
        return
        
    print(f"Sending welcome/topic prompt email to {email_address}...")
    
    try:
        # We need a separate SMTP connection since this is a one-off task
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
            server.login(SENDER_EMAIL, APP_PASSWORD)
            
            msg = EmailMessage()
            msg['Subject'] = "Welcome! Set Your Personalized Newsletter Topic Now"
            msg['From'] = SENDER_EMAIL
            msg['To'] = email_address
            
            body = (
                f"Hi there!\n\n"
                f"Thank you for signing up for your personalized weekly newsletter.\n\n"
                f"To get started, simply **REPLY to this email** with the subject line containing your desired topic.\n\n"
                f"Examples:\n"
                f"- Subject: technology\n"
                f"- Subject: climate change\n"
                f"- Subject: tesla\n\n"
                f"Your first personalized newsletter will be sent next week!"
            )
            msg.set_content(body)
            
            server.send_message(msg)
            
    except Exception as e:
        print(f"Error sending welcome email to {email_address}: {e}")


# DISPATCH FUNCTION
def dispatch_newsletters(db_conn):
    """The main automation loop: fetches subs, generates content, and sends emails."""
    
    # 1. Get all subscriptions (list of tuples: (email, topic))
    subscriptions = get_all_subscriptions(db_conn)
    
    if not subscriptions:
        print("No active subscriptions found to dispatch.")
        return
        
    print(f"\nDispatching newsletters to {len(subscriptions)} subscriber(s)...")

    try:
        # Connect to SMTP server once outside the loop
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
            server.login(SENDER_EMAIL, APP_PASSWORD)
            
            for email, topic in subscriptions:
                # 2. Generate personalized news content
                news_content = generate_news_content(topic)
                
                # 3. Construct the email message
                msg = EmailMessage()
                msg['Subject'] = f"Your Weekly Personalized Update: {topic.title()}"
                msg['From'] = SENDER_EMAIL
                msg['To'] = email
                
                # Format the final email body
                body = (
                    f"Hi there!\n\n"
                    f"Here is your personalized weekly news update on **{topic}**:\n\n"
                    f"{news_content}\n\n"
                    f"To change your topic, simply reply to this email with a new subject (e.g., 'space travel').\n"
                    f"To unsubscribe, reply with the word 'UNSUBSCRIBE'."
                )
                msg.set_content(body)
                
                # 4. Send the email
                server.send_message(msg)
                
                print(f"Sent newsletter to {email} on topic: {topic}")

    except Exception as e:
        print(f"Error dispatching newsletters: {e}")

# JUNK CLEANUP
def cleanup_junk_subscriptions(db_conn):
    """Deletes subscriptions where the topic length suggests it's junk data."""
    cursor = db_conn.cursor()
    
    # We delete any row where the topic is longer than 100 characters.
    # This safely targets the spam/HTML topics while keeping valid short topics.
    cursor.execute(
        "DELETE FROM subscriptions WHERE LENGTH(topic) > 100"
    )
    
    # Check how many rows were deleted
    deleted_rows = cursor.rowcount
    db_conn.commit()
    
    if deleted_rows > 0:
        print(f"🧹 Cleaned up and deleted {deleted_rows} junk subscription(s).")
    return deleted_rows


# EXECUTION
if __name__ == "__main__":
    # 1. Setup the database connection
    conn = setup_database()
    
    if conn:
        # Process all incoming replies (THIS IS THE LINE YOU NEEDED TO COMPLETE)
        process_replies(conn) 

        # Clean up bad data before dispatching 
        cleanup_junk_subscriptions(conn)

        # Dispatch weekly newsletter to all subscribers
        dispatch_newsletters(conn)
        
        # Close the database connection when done
        conn.close()
