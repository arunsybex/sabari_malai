from datetime import datetime

import requests, time, json

username = "srikanth.antigen@gmail.com"
password = "sbi.srikanth1984@M"
booking_date = "2025-12-26"
userId = ""

darshanBookingPilgrimIdList = [25086196]
darshanBookingPilgrimList = []

websiteSession = requests.session()

def login():
    try:
        global userId, websiteSession
        loginUri = "https://sabarimalaonline.org/api/tof/authenticateEntry"
        res = websiteSession.post(loginUri, data={
            "username": username,
            "password": password,
        })
        if res.json().get("loginSuccess", "False") == "False":
            return False
        print(res.json().get("userId"))
        userId = res.json().get("userId")
        print(res.headers['tof-auth-token'])
        websiteSession.headers.update({'tof-auth-token': res.headers['tof-auth-token']})
        return True

    except Exception as e:
        print(e)
        return False

def addToCart(slotName, slotId, bookingList):
    payload = {
        "darshanBookingModel":{
            "bookingSelfOther":"group",
            "darshanDate": datetime.strptime(booking_date, "%Y-%m-%d").strftime("%d-%b-%Y"),
            "reportingMasterId":"1",
            "channelTypeId":100001,
            "darshanTypeId":100001,
            "slotId":slotId,
            "slotName":slotName,
            "noOfPersons":len(bookingList),
            "ticketPriceTotal":"",
            "userId":userId,
            "serviceTypeId":"100001",
            "darshanBookingPilgrimList":bookingList,
            "prasadamBookingList":[]
        },
        "pilgrimWelfareDetailsModel": {"totalWelfareAmount":0}
    }
    cartUri = "https://sabarimalaonline.org/api/tofcart/addToWishlist"
    response = websiteSession.post(cartUri, json=payload)
    if response.status_code != 200:
        print(response)
        return False
    cartResponse = response.json()
    print(cartResponse)
    print("Cart ID : " + cartResponse['cartId'])

    txUri = "https://sabarimalaonline.org/api/tofcart/cartTransaction"
    payloadTx = {
        "cartId" : cartResponse['cartId']
    }
    response = websiteSession.post(txUri, json=payloadTx)
    if response.status_code != 200:
        print(response)
    print("Booking success")
    print(response.json())
    return True

def getPilgrimList():
    try:
        pilgrimUri = "https://sabarimalaonline.org/api/master/getMasterList"
        response = websiteSession.post(pilgrimUri, json={"imageFlag": False})
        if response.status_code == 200:
            pilgrimList = response.json().get("masterListDetailsModel",[])
            return [{
                "pilgrimMasterId": item.get("pilgrimId"),
                "firstName": item.get("firstName"),
                "lastName": item.get("lastName"),
                "dateOfBirth": item.get("dob"),
                "mobileNumber": item.get("mobileNumber"),
                "gender": item.get("gender"),
                "idProofType": item.get("idProofType"),
                "idProofNumber": item.get("idProofNumber"),
                "addressLine1": item.get("addressLine1"),
                "addressLine2" : item.get("addressLine2"),
                "city": item.get("city"),
                "state": item.get("state"),
                "country": item.get("country"),
                "pincode": item.get("pincode"),
                "image": item.get("imagePath"),
                "newImage" : None,
                "registrationStatus": item.get("registrationStatus"),
                "baliTharpanam" : ""
            } for item in pilgrimList if item["pilgrimId"] in darshanBookingPilgrimIdList]
    except Exception as e:
        print(e)
        return []
if __name__ == "__main__":
    is_login = login()
    if not is_login:
        print("Login failed")
        exit()
    print("login successful")
    darshanBookingPilgrimList = getPilgrimList()
    if len(darshanBookingPilgrimList) == 0:
        print("no pilgrim list")
        exit()

    print("total pilgrim list: " + str(len(darshanBookingPilgrimList)))

    mainUri = "https://sabarimalaonline.org/api/eDarshan/darshanAvailability/"+booking_date+"/100001"
    while True:
        time.sleep(5)
        res = websiteSession.post(mainUri)
        if res.status_code == 200:
            darshan = res.json()
            print(darshan)
            if len(darshan["darshanSlots"]) > 0:
                for slot in darshan["darshanSlots"]:
                    # if slot["noOfTicketsAvailable"] >= len(darshanBookingPilgrimList):
                    print(f"found {slot['noOfTicketsAvailable']} slots on {slot['slotName']}")
                    addToCart(slot["slotName"], slot["slotId"], darshanBookingPilgrimList[0:slot["noOfTicketsAvailable"]])
                    darshanBookingPilgrimList = darshanBookingPilgrimList[slot["noOfTicketsAvailable"]: len(darshanBookingPilgrimList)]
                    if len(darshanBookingPilgrimList) == 0:
                        exit()
                    else:
                        print(darshanBookingPilgrimList)
                        print(f"Pending {len(darshanBookingPilgrimList)}")
        else:
            print(res)
