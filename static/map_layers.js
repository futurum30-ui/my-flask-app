// SchoolGeo 레이어 초기화
map.on('load', function() {
    // SchoolGeo 레이어 추가 (초기에는 숨김)
    map.addLayer({
        'id': 'school-geo',
        'type': 'circle',
        'source': 'school-geo',
        'paint': {
            'circle-radius': 8,
            'circle-color': '#ff0000',
            'circle-opacity': 0.8,
            'circle-stroke-width': 2,
            'circle-stroke-color': '#ffffff'
        },
        'layout': {
            'visibility': 'none'
        }
    });
});

// 팝업 내용 생성
const popupContent = `
    <div class="popup-container">
        <div class="popup-header">
            <h4 class="popup-title">${feature.properties.NAME}</h4>
            <div class="popup-subtitle">${feature.properties.ADDRESS}</div>
        </div>
        <div class="popup-body">
            <div class="popup-section">
                <div class="popup-row">
                    <span class="popup-label">전화번호:</span>
                    <span class="popup-value">${feature.properties.TEL}</span>
                </div>
                <div class="popup-row">
                    <span class="popup-label">운영시간:</span>
                    <span class="popup-value">${feature.properties.OPER_TIME}</span>
                </div>
                <div class="popup-row">
                    <span class="popup-label">휴무일:</span>
                    <span class="popup-value">${feature.properties.CLOSE_DAY}</span>
                </div>
                <div class="popup-row">
                    <span class="popup-label">주차:</span>
                    <span class="popup-value">${feature.properties.PARKING}</span>
                </div>
            </div>
            <div class="popup-section">
                <div class="popup-row">
                    <span class="popup-label">진료과목:</span>
                    <span class="popup-value">${feature.properties.MEDICAL_SUBJECT}</span>
                </div>
                <div class="popup-row">
                    <span class="popup-label">의사수:</span>
                    <span class="popup-value">${feature.properties.DOCTOR_COUNT}</span>
                </div>
                <div class="popup-row">
                    <span class="popup-label">병상수:</span>
                    <span class="popup-value">${feature.properties.BED_COUNT}</span>
                </div>
            </div>
        </div>
        <div class="popup-footer">
            <a href="https://map.kakao.com/link/to/${feature.properties.NAME},${feature.geometry.coordinates[1]},${feature.geometry.coordinates[0]}" 
               class="popup-button" target="_blank">
                <i class="fas fa-directions"></i> 길찾기
            </a>
        </div>
    </div>
`;

// 팝업 생성
const popup = new mapboxgl.Popup({ 
    offset: 25,
    maxWidth: '300px',
    className: 'custom-popup'
})
    .setHTML(popupContent)
    .addTo(map);

// 통합된 스타일 정의
const combinedStyle = `
    /* Mapbox GL JS 기본 스타일 오버라이드 */
    .mapboxgl-popup {
        max-width: 300px !important;
        width: 300px !important;
    }
    .mapboxgl-popup-content {
        padding: 0 !important;
        border-radius: 12px !important;
        box-shadow: 0 4px 12px rgba(0,0,0,0.15) !important;
        width: 100% !important;
    }

    /* 커스텀 팝업 스타일 */
    .popup-container {
        font-family: 'Noto Sans KR', sans-serif;
        width: 100%;
        background: white;
        overflow: hidden;
    }
    .popup-header {
        background: #f8f9fa;
        padding: 16px;
        border-bottom: 1px solid #e9ecef;
    }
    .popup-title {
        margin: 0;
        font-size: 18px;
        font-weight: 600;
        color: #2c3e50;
    }
    .popup-subtitle {
        margin-top: 4px;
        font-size: 14px;
        color: #6c757d;
    }
    .popup-body {
        padding: 16px;
    }
    .popup-section {
        margin-bottom: 12px;
    }
    .popup-section:last-child {
        margin-bottom: 0;
    }
    .popup-row {
        display: flex;
        margin-bottom: 8px;
        font-size: 14px;
    }
    .popup-row:last-child {
        margin-bottom: 0;
    }
    .popup-label {
        flex: 0 0 80px;
        color: #6c757d;
        font-weight: 500;
    }
    .popup-value {
        flex: 1;
        color: #2c3e50;
    }
    .popup-footer {
        padding: 12px 16px;
        background: #f8f9fa;
        border-top: 1px solid #e9ecef;
        text-align: center;
    }
    .popup-button {
        display: inline-block;
        padding: 8px 16px;
        background: #4a89dc;
        color: white;
        text-decoration: none;
        border-radius: 6px;
        font-size: 14px;
        font-weight: 500;
        transition: background 0.2s;
    }
    .popup-button:hover {
        background: #3a79cc;
    }
    .popup-button i {
        margin-right: 4px;
    }

    /* 모바일 환경 스타일 */
    @media (max-width: 768px) {
        .mapboxgl-popup {
            max-width: 200px !important;
            width: 200px !important;
        }
        .mapboxgl-popup-content {
            width: 100% !important;
        }
        .popup-container {
            width: 100%;
        }
        .popup-header {
            padding: 10px;
        }
        .popup-title {
            font-size: 14px;
        }
        .popup-subtitle {
            font-size: 12px;
        }
        .popup-body {
            padding: 10px;
        }
        .popup-row {
            font-size: 12px;
            margin-bottom: 6px;
        }
        .popup-label {
            flex: 0 0 60px;
        }
        .popup-footer {
            padding: 8px 10px;
        }
        .popup-button {
            padding: 6px 12px;
            font-size: 12px;
        }
    }
`;

// 스타일 시트 생성 및 적용
if (!document.getElementById('map-popup-styles')) {
    const styleSheet = document.createElement('style');
    styleSheet.id = 'map-popup-styles';
    styleSheet.textContent = combinedStyle;
    document.head.appendChild(styleSheet);
} 