from ultralytics import YOLO
YOLO('yolo11n.pt').train(data='data.yaml')
