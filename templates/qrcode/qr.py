import qrcode

# QR에 넣을 데이터 (URL, 텍스트 등 아무거나 가능)
data = "https://qnstjrrydbr.pythonanywhere.com/"

# QR 코드 생성
img = qrcode.make(data)

# 이미지 파일로 저장 (PNG, JPG 등 가능)
img.save("설문.png")
