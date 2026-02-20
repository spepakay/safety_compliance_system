import cv2
from ultralytics import YOLO
import random

cap = cv2.VideoCapture('/home/chaithu/Desktop/work/video_analytics/data/attachments/VID-20251120-WA0066.mp4')

person_model = YOLO('models/yolov8n.pt')
ppe_model = YOLO('models/best.pt')

required_labels = ["Hardhat", "NO-Hardhat", "Safety Vest", "NO-Safety Vest"]

# get all the labels from PPE and assign colors to each of the ppe
labels = ppe_model.names
colors = {}
for label in labels:
    colors[labels[label]] = [random.randint(0, 255), random.randint(0, 255), random.randint(0, 255)]


# for each froame perform person detection first
while True:
    ret, frame = cap.read()
    if not ret:
        break
    person_results = person_model(frame)

    # for person results take each person and perform ppe detection on the top of the person
    for person in person_results[0]:

        if int(person.boxes.cls[0]) != 0 and person.boxes.conf[0] < 0.5:
            continue

        # get the bounding box of the person
        x1, y1, x2, y2 = person.boxes.xyxy[0]

        # draw bounding boxes of the person on the frame 
        cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)

        # crop the person from the frame
        person_img = frame[int(y1):int(y2), int(x1):int(x2)]
        ppe_results = ppe_model(person_img)


        ppe_idx = 1
        # draw ppe results on the frame
        for ppe in ppe_results[0]:

            # get the actual bounding box on th frame from the ppe results
            ppe_x1, ppe_y1, ppe_x2, ppe_y2 = ppe.boxes.xyxy[0]
            ppe_x1 = int(ppe_x1 + x1)
            ppe_y1 = int(ppe_y1 + y1)
            ppe_x2 = int(ppe_x2 + x1)
            ppe_y2 = int(ppe_y2 + y1)   

            # get the ppe label
            lab = ppe.names[int(ppe.boxes.cls[0])]
            if lab not in required_labels:
                continue

            # cv2.rectangle(frame, (int(ppe_x1), int(ppe_y1)), (int(ppe_x2), int(ppe_y2)), colors[lab], 2)
            
            # keep the text inside the box
            cv2.putText(frame, lab, (int(x1), int(y1) + 30 * ppe_idx), cv2.FONT_HERSHEY_SIMPLEX, 0.5, colors[lab], 2)
            
            ppe_idx += 1
        
    cv2.imshow('frame', frame)
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()


