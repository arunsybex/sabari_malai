#!/usr/bin/env python3

import time
import logging
import requests

from datetime import datetime

# ============================================================
# CONFIGURATION
# ============================================================

USERNAME = "8973737971"
PASSWORD = "Sankar123@"

BOOKING_DATE = "2026-12-4"

PILGRIM_IDS = [
    29176115,
    29176370,
    28537728,
    29176527,
    29176220
]

POLL_INTERVAL = 5
RELOGIN_INTERVAL = 300  # 5 minutes in seconds
REQUEST_TIMEOUT = (10, 30)

BASE_URL = "https://sabarimalaonline.org/api"

LOGIN_URL = f"{BASE_URL}/tof/authenticateEntry"
PILGRIM_URL = f"{BASE_URL}/master/getMasterList"
ADD_TO_CART_URL = f"{BASE_URL}/tofcart/addToWishlist"
TRANSACTION_URL = f"{BASE_URL}/tofcart/cartTransaction"

AVAILABILITY_URL = (
    f"{BASE_URL}/eDarshan/darshanRoutewiseAvailability"
)


# ============================================================
# LOGGING
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

logger = logging.getLogger("sabarimala")


# ============================================================
# SABARIMALA CLIENT
# ============================================================

class SabarimalaClient:

    def __init__(self):
        self.session = requests.Session()
        self.user_id = None
        self.last_login_time = 0.0

        self.session.headers.update({
            "Accept": "application/json, text/plain, */*",
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/156.0.0.0 Safari/537.36"
            ),
        })

    # --------------------------------------------------------
    # COMMON POST REQUEST
    # --------------------------------------------------------

    def post(self, url, **kwargs):
        response = self.session.post(
            url,
            timeout=REQUEST_TIMEOUT,
            **kwargs
        )
        response.raise_for_status()
        return response

    # --------------------------------------------------------
    # LOGIN & PERIODIC RE-LOGIN
    # --------------------------------------------------------

    def login(self):
        try:
            logger.info("Logging in...")
            response = self.post(
                LOGIN_URL,
                data={
                    "username": USERNAME,
                    "password": PASSWORD,
                }
            )

            data = response.json()

            if data.get("loginSuccess") not in (
                True, "True", "true", 1, "1"
            ):
                logger.error("Login failed: %s", data)
                return False

            auth_token = response.headers.get("tof-auth-token")

            if not auth_token:
                logger.error("Authentication token missing")
                return False

            self.user_id = data.get("userId")
            self.last_login_time = time.monotonic()

            self.session.headers.update({
                "tof-auth-token": auth_token
            })

            logger.info("Login successful (User ID: %s)", self.user_id)
            return True

        except (requests.RequestException, ValueError) as e:
            logger.error("Login error: %s", e)
            return False

    def ensure_logged_in(self, force=False):
        elapsed = time.monotonic() - self.last_login_time
        if force or elapsed >= RELOGIN_INTERVAL:
            if not force:
                logger.info(
                    "5 minutes elapsed (%.0fs). Re-logging in...",
                    elapsed
                )
            return self.login()
        return True

    # --------------------------------------------------------
    # BUILD PILGRIM & NOMINEE PAYLOADS
    # --------------------------------------------------------

    @staticmethod
    def build_pilgrim_list(pilgrim_list: list) -> tuple[list, list]:
        mainList = []
        nominiList = []

        for item in pilgrim_list:
            first_name = item.get("firstName") or ""
            last_name = item.get("lastName") or ""
            age = item.get("age")

            try:
                nominee_age = int(age) + 25 if age is not None else None
            except (ValueError, TypeError):
                nominee_age = None

            pilgrim = {
                "pilgrimMasterId": item.get("pilgrimId"),
                "firstName": first_name,
                "lastName": last_name,
                "dateOfBirth": item.get("dob"),
                "mobileNumber": item.get("mobileNumber"),
                "gender": item.get("gender"),
                "idProofType": item.get("idProofType"),
                "idProofNumber": item.get("idProofNumber"),
                "addressLine1": item.get("addressLine1"),
                "addressLine2": item.get("addressLine2"),
                "city": item.get("city"),
                "state": item.get("state"),
                "country": item.get("country"),
                "pincode": item.get("pincode"),
                "image": item.get("imagePath"),
                "newImage": None,
                "registrationStatus": item.get("registrationStatus"),
                "baliTharpanam": ""
            }

            nominee = {
                "pilgrimMasterId": item.get("pilgrimId"),
                "pilgrimName": f"{first_name} {last_name}".strip(),
                "nomineeName": last_name,
                "nomineeAge": nominee_age,
                "relationshipId": "1"
            }

            mainList.append(pilgrim)
            nominiList.append(nominee)

        return mainList, nominiList

    # --------------------------------------------------------
    # GET PILGRIM LIST
    # --------------------------------------------------------

    def get_pilgrim_list(self):
        try:
            logger.info("Fetching pilgrim list...")

            response = self.post(
                PILGRIM_URL,
                json={"imageFlag": False}
            )

            data = response.json()
            pilgrim_list = data.get("masterListDetailsModel", [])

            if not isinstance(pilgrim_list, list):
                logger.error("Invalid pilgrim response")
                return [], []

            requested_ids = {str(x) for x in PILGRIM_IDS}

            selected_pilgrims = [
                item for item in pilgrim_list
                if str(item.get("pilgrimId")) in requested_ids
            ]

            found_ids = {
                str(item.get("pilgrimId"))
                for item in selected_pilgrims
            }

            missing_ids = requested_ids - found_ids

            if missing_ids:
                logger.warning(
                    "Missing pilgrim IDs (will be skipped): %s",
                    sorted(missing_ids)
                )

            logger.info(
                "Total pilgrims found: %d",
                len(selected_pilgrims)
            )

            return self.build_pilgrim_list(selected_pilgrims)

        except (requests.RequestException, ValueError) as e:
            logger.error("Get pilgrim error: %s", e)
            return [], []

    # --------------------------------------------------------
    # CHECK AVAILABILITY
    # --------------------------------------------------------

    def check_availability(self):
        try:
            url = f"{AVAILABILITY_URL}/{BOOKING_DATE}/100001/1"
            response = self.post(url)
            data = response.json()

            slots = data.get("darshanSlots", [])

            if not isinstance(slots, list):
                logger.warning("Invalid slot response")
                return None

            return slots

        except requests.HTTPError as e:
            logger.error("Availability HTTP error: %s", e)
            if e.response is not None and e.response.status_code in (401, 403):
                self.ensure_logged_in(force=True)
            return None

        except (requests.RequestException, ValueError) as e:
            logger.error("Availability error: %s", e)
            return None

    # --------------------------------------------------------
    # TRANSACTION RESULT
    # --------------------------------------------------------

    @staticmethod
    def transaction_success(data):
        if not isinstance(data, dict):
            return True

        for key in (
            "success",
            "isSuccessful",
            "is_successful",
            "transactionSuccess",
            "bookingSuccess",
        ):
            if key in data:
                value = data[key]
                if value in (False, "False", "false", 0, "0"):
                    return False
                if value in (True, "True", "true", 1, "1"):
                    return True

        for key in (
            "error",
            "errors",
            "bookingFailed",
            "transactionFailed",
        ):
            value = data.get(key)
            if value not in (None, False, "", [], {}):
                return False

        status = str(data.get("status", "")).lower()

        if status in ("failed", "failure", "rejected", "cancelled"):
            return False

        if status in ("success", "successful", "confirmed", "booked"):
            return True

        return True

    # --------------------------------------------------------
    # CART TRANSACTION
    # --------------------------------------------------------

    def cart_transaction(self, cart_id):
        try:
            logger.info("Processing cart: %s", cart_id)

            response = self.post(
                TRANSACTION_URL,
                json={"cartId": cart_id}
            )

            data = response.json()

            if self.transaction_success(data):
                logger.info("Transaction accepted for cart: %s", cart_id)
                return True

            logger.error("Transaction failed for cart: %s (%s)", cart_id, data)
            return False

        except (requests.RequestException, ValueError) as e:
            logger.error(
                "Transaction error for cart %s: %s",
                cart_id,
                e
            )
            return False

    # --------------------------------------------------------
    # ADD TO CART (SINGLE PILGRIM)
    # --------------------------------------------------------

    def add_to_cart(self, slot, booking_list, nominee_list):
        try:
            slot_name = slot.get("slotName")
            slot_id = slot.get("slotId")

            booking_date = datetime.strptime(
                BOOKING_DATE,
                "%Y-%m-%d"
            ).strftime("%d-%b-%Y")

            payload = {
                "darshanBookingModel": {
                    "bookingSelfOther": "group",
                    "darshanDate": booking_date,
                    "reportingMasterId": "1",
                    "channelTypeId": 100001,
                    "darshanTypeId": 100001,
                    "slotId": slot_id,
                    "slotName": slot_name,
                    "noOfPersons": len(booking_list),
                    "ticketPriceTotal": "",
                    "userId": self.user_id,
                    "serviceTypeId": "100001",
                    "darshanBookingPilgrimList": booking_list,
                    "darshanBookingPilgrimNomineeList": nominee_list,
                    "prasadamBookingList": []
                },
                "pilgrimWelfareDetailsModel": {
                    "totalWelfareAmount": 0
                }
            }

            logger.info(
                "Adding pilgrim %s to slot %s",
                booking_list[0].get("pilgrimMasterId"),
                slot_name
            )

            response = self.post(
                ADD_TO_CART_URL,
                json=payload
            )

            data = response.json()
            cart_id = data.get("cartId")

            if not cart_id:
                logger.error("Cart ID missing: %s", data)
                return False

            logger.info("Cart created: %s", cart_id)
            return self.cart_transaction(cart_id)

        except requests.HTTPError as e:
            logger.error("Add to cart HTTP error: %s", e)
            if e.response is not None and e.response.status_code in (401, 403):
                self.ensure_logged_in(force=True)
            return False

        except (requests.RequestException, ValueError) as e:
            logger.error("Add to cart error: %s", e)
            return False

    # --------------------------------------------------------
    # HELPER TO REMOVE ID FROM GLOBAL PILGRIM_IDS
    # --------------------------------------------------------

    @staticmethod
    def remove_from_pilgrim_ids(pilgrim_id):
        for existing_id in list(PILGRIM_IDS):
            if str(existing_id) == str(pilgrim_id):
                PILGRIM_IDS.remove(existing_id)
                logger.info(
                    "Removed pilgrim ID %s from PILGRIM_IDS. Remaining array: %s",
                    existing_id,
                    PILGRIM_IDS
                )
                break

    # --------------------------------------------------------
    # BOOKING LOOP (PER-PILGRIM WITH SKIP ON ERROR)
    # --------------------------------------------------------

    def process_booking(self, pilgrims, nominees):
        if len(pilgrims) != len(nominees):
            logger.error("Pilgrim and nominee list lengths do not match")
            return [], list(pilgrims)

        pending = list(pilgrims)
        pending_nominees = list(nominees)

        booked = []
        skipped = []

        total = len(pending)

        logger.info("=" * 50)
        logger.info("STARTING DARSHAN BOOKING")
        logger.info("Total pilgrims: %d", total)
        logger.info("Booking date: %s", BOOKING_DATE)
        logger.info("=" * 50)

        while pending:
            # Check if 5 minutes have elapsed since last login
            if not self.ensure_logged_in():
                logger.warning(
                    "Re-login failed. Retrying in %d seconds...",
                    POLL_INTERVAL
                )
                time.sleep(POLL_INTERVAL)
                continue

            logger.info("Checking slot availability...")
            logger.info("Pending pilgrims: %d", len(pending))

            slots = self.check_availability()

            if not slots:
                logger.info(
                    "No slots available. Retrying in %d seconds",
                    POLL_INTERVAL
                )
                time.sleep(POLL_INTERVAL)
                continue

            seen_slots = set()

            for slot in slots:
                if not pending:
                    break

                slot_id = slot.get("slotId")
                if slot_id is None or slot_id in seen_slots:
                    continue

                seen_slots.add(slot_id)

                try:
                    available = int(slot.get("noOfTicketsAvailable", 0))
                except (ValueError, TypeError):
                    continue

                if available <= 0:
                    continue

                # Book one pilgrim at a time within this slot's available capacity
                while available > 0 and pending:
                    if not self.ensure_logged_in():
                        break

                    current_pilgrim = pending[0]
                    current_nominee = pending_nominees[0]
                    pilgrim_id = current_pilgrim.get("pilgrimMasterId")

                    logger.info("-" * 40)
                    logger.info(
                        "Slot: %s | Available: %d | Processing Pilgrim ID: %s",
                        slot.get("slotName"),
                        available,
                        pilgrim_id
                    )

                    try:
                        result = self.add_to_cart(
                            slot,
                            [current_pilgrim],
                            [current_nominee]
                        )
                    except Exception as e:
                        logger.error(
                            "Unexpected error for pilgrim %s: %s",
                            pilgrim_id,
                            e
                        )
                        result = False

                    if result is True:
                        booked.append(current_pilgrim)
                        pending.pop(0)
                        pending_nominees.pop(0)
                        available -= 1

                        # Remove booked ID from PILGRIM_IDS array
                        self.remove_from_pilgrim_ids(pilgrim_id)

                        logger.info(
                            "BOOKING SUCCESS for Pilgrim ID: %s (Remaining: %d)",
                            pilgrim_id,
                            len(pending)
                        )
                    else:
                        # Skip this pilgrim on any error and continue to next ID
                        logger.warning(
                            "Error occurred for Pilgrim ID %s. Skipping and moving to next ID.",
                            pilgrim_id
                        )
                        skipped.append(current_pilgrim)
                        pending.pop(0)
                        pending_nominees.pop(0)

            if not pending:
                break

            logger.info(
                "Next availability check in %d seconds",
                POLL_INTERVAL
            )
            time.sleep(POLL_INTERVAL)

        return booked, skipped


# ============================================================
# MAIN
# ============================================================

def main():
    if not USERNAME or not PASSWORD:
        logger.error("Username/password missing")
        return

    if not PILGRIM_IDS:
        logger.error("No pilgrim IDs configured")
        return

    if len(PILGRIM_IDS) != len(set(PILGRIM_IDS)):
        logger.error("Duplicate pilgrim IDs")
        return

    try:
        datetime.strptime(BOOKING_DATE, "%Y-%m-%d")
    except ValueError:
        logger.error("Invalid booking date")
        return

    client = SabarimalaClient()

    try:
        # 1. Initial Login
        if not client.login():
            logger.error("Initial login failed")
            return

        # 2. Get pilgrims and nominees
        pilgrims, nominees = client.get_pilgrim_list()

        if not pilgrims:
            logger.error("No valid pilgrims found")
            return

        # 3. Booking loop
        booked, skipped = client.process_booking(
            pilgrims,
            nominees
        )

        # 4. Final report
        print("\n" + "=" * 50)
        print("SABARIMALA BOOKING REPORT")
        print("=" * 50)
        print("Date:", BOOKING_DATE)
        print("Booked:", len(booked))
        print("Skipped (Errors):", len(skipped))
        print("Remaining PILGRIM_IDS array:", PILGRIM_IDS)

        print("\nBooked Pilgrims:")
        for item in booked:
            print(item["pilgrimMasterId"])

        print("\nSkipped Pilgrims:")
        for item in skipped:
            print(item["pilgrimMasterId"])

        print("=" * 50)

    except KeyboardInterrupt:
        logger.warning("Stopped by user")

    finally:
        client.session.close()


# ============================================================
# RUN
# ============================================================

if __name__ == "__main__":
    main()
