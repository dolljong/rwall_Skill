# 역T형 옹벽 계산 레포트

## 입력값 (단위 포함)
- H: 4.500 m (옹벽 높이)
- toe: 1.500 m
- heel: 3.000 m
- t_stem: 0.400 m
- t_base: 0.500 m
- gamma_s: 20.000 kN/m^3
- phi: 30.000 deg
- q: 10.000 kPa
- gamma_c: 25.000 kN/m^3
- mu: 0.600
- qa_allow: 30000.000 kPa
- fck: 30.000 MPa
- fy: 400.000 MPa
- phi_flex: 0.850
- cover: 90.000 mm
- bar_dia: 19.000 mm
- fs_sliding_min: 1.500
- fs_overturning_min: 2.000
- require_no_tension: True

## 단계별 계산 (수식 - 변수대입 - 결과값)
### 기초 폭 B
- 수식: B = toe + heel + t_stem
- 변수대입: B = 1.500 + 3.000 + 0.400
- 결과값: B = 4.900 m

### 주동토압계수 Ka
- 수식: Ka = tan(45 - phi/2)^2
- 변수대입: Ka = tan(45 - 30.000/2)^2
- 결과값: Ka = 0.333

### 삼각분포 주동토압 Pa_tri
- 수식: Pa_tri = 0.500 * Ka * gamma_s * H^2
- 변수대입: Pa_tri = 0.500 * 0.333 * 20.000 * 4.500^2
- 결과값: Pa_tri = 67.500 kN/m

### 상재하중 토압 Pa_rect
- 수식: Pa_rect = Ka * q * H
- 변수대입: Pa_rect = 0.333 * 10.000 * 4.500
- 결과값: Pa_rect = 15.000 kN/m

### 총 수평토압 Pa
- 수식: Pa = Pa_tri + Pa_rect
- 변수대입: Pa = 67.500 + 15.000
- 결과값: Pa = 82.500 kN/m

### 기초 자중 W_base
- 수식: W_base = gamma_c * B * t_base
- 변수대입: W_base = 25.000 * 4.900 * 0.500
- 결과값: W_base = 61.250 kN/m

### 벽체 자중 W_stem
- 수식: W_stem = gamma_c * t_stem * H
- 변수대입: W_stem = 25.000 * 0.400 * 4.500
- 결과값: W_stem = 45.000 kN/m

### 힐 상부 토사중량 W_soil_heel
- 수식: W_soil_heel = gamma_s * heel * H
- 변수대입: W_soil_heel = 20.000 * 3.000 * 4.500
- 결과값: W_soil_heel = 270.000 kN/m

### 총 연직하중 N
- 수식: N = W_base + W_stem + W_soil_heel
- 변수대입: N = 61.250 + 45.000 + 270.000
- 결과값: N = 376.250 kN/m

### 레버암 x_base
- 수식: x_base = B/2
- 변수대입: x_base = 4.900/2
- 결과값: x_base = 2.450 m

### 레버암 x_stem
- 수식: x_stem = toe + t_stem/2
- 변수대입: x_stem = 1.500 + 0.400/2
- 결과값: x_stem = 1.700 m

### 레버암 x_soil
- 수식: x_soil = toe + t_stem + heel/2
- 변수대입: x_soil = 1.500 + 0.400 + 3.000/2
- 결과값: x_soil = 3.400 m

### 저항모멘트 Mr (토우 기준)
- 수식: Mr = W_base*x_base + W_stem*x_stem + W_soil_heel*x_soil
- 변수대입: Mr = 61.250*2.450 + 45.000*1.700 + 270.000*3.400
- 결과값: Mr = 1144.562 kN*m/m

### 전도모멘트 Mo (토우 기준)
- 수식: Mo = Pa_tri*(H/3) + Pa_rect*(H/2)
- 변수대입: Mo = 67.500*(4.500/3) + 15.000*(4.500/2)
- 결과값: Mo = 135.000 kN*m/m

### 수동저항 Pp
- 수식: Pp = 0.500 * Kp * gamma_p * t_base^2 (include_passive=True일 때만)
- 변수대입: Pp = 0 (include_passive=False)
- 결과값: Pp = 0.000 kN/m

### 활동 안전율 FS_sliding
- 수식: FS_sliding = (mu*N + Pp) / Pa
- 변수대입: FS_sliding = (0.600*376.250 + 0.000) / 82.500
- 결과값: FS_sliding = 2.736

### 전도 안전율 FS_overturning
- 수식: FS_overturning = Mr / Mo
- 변수대입: FS_overturning = 1144.562 / 135.000
- 결과값: FS_overturning = 8.478

### 합력 작용점 x_res
- 수식: x_res = (Mr - Mo) / N
- 변수대입: x_res = (1144.562 - 135.000) / 376.250
- 결과값: x_res = 2.683 m

### 편심 e
- 수식: e = B/2 - x_res
- 변수대입: e = 4.900/2 - 2.683
- 결과값: e = -0.233 m

### 평균지반반력 qavg
- 수식: qavg = N/B
- 변수대입: qavg = 376.250 / 4.900
- 결과값: qavg = 76.786 kPa

### 최대지반반력 qmax
- 수식: qmax = (N/B) * (1 + 6e/B)
- 변수대입: qmax = (376.250/4.900) * (1 + 6*-0.233/4.900)
- 결과값: qmax = 54.857 kPa

### 최소지반반력 qmin
- 수식: qmin = (N/B) * (1 - 6e/B)
- 변수대입: qmin = (376.250/4.900) * (1 - 6*-0.233/4.900)
- 결과값: qmin = 98.714 kPa

### 유효깊이 d_stem
- 수식: d_stem = t_stem - (cover + bar_dia/2)/1000
- 변수대입: d_stem = 0.400 - (90.000 + 19.000/2)/1000
- 결과값: d_stem = 0.300 m

### 유효깊이 d_base
- 수식: d_base = t_base - (cover + bar_dia/2)/1000
- 변수대입: d_base = 0.500 - (90.000 + 19.000/2)/1000
- 결과값: d_base = 0.400 m

### 힐 등분포하중 q_heel
- 수식: q_heel = gamma_s*H + q
- 변수대입: q_heel = 20.000*4.500 + 10.000
- 결과값: q_heel = 100.000 kPa

### 토우 등분포상향하중 q_toe
- 수식: q_toe = N/B
- 변수대입: q_toe = 376.250 / 4.900
- 결과값: q_toe = 76.786 kPa

### 벽체 휨모멘트 Mu_stem
- 수식: Mu_stem = Pa * H / 3
- 변수대입: Mu_stem = 82.500 * 4.500 / 3
- 결과값: Mu_stem = 123.750 kN*m/m

### 힐 휨모멘트 Mu_heel
- 수식: Mu_heel = (gamma_s*H + q) * heel^2 / 2
- 변수대입: Mu_heel = (20.000*4.500 + 10.000) * 3.000^2 / 2
- 결과값: Mu_heel = 450.000 kN*m/m

### 토우 휨모멘트 Mu_toe
- 수식: Mu_toe = (N/B) * toe^2 / 2
- 변수대입: Mu_toe = (376.250/4.900) * 1.500^2 / 2
- 결과값: Mu_toe = 86.384 kN*m/m

### 벽체 철근량 As 계수
- 수식: A=-phi*fy^2/(2*0.850*fck*b), B=phi*fy*d, C=-Mu
- 변수대입: A=-2.667, B=102170.000, C=-123750000.000, disc=B^2-4AC=9118708900.000
- 결과값: A*As^2 + B*As + C = 0

### 벽체 철근량 As 근의공식
- 수식: As = (-B ± sqrt(B^2-4AC)) / (2A)
- 변수대입: As1 = (-102170.000 + sqrt(9118708900.000))/(2*-2.667), As2 = (-102170.000 - sqrt(9118708900.000))/(2*-2.667)
- 결과값: As1 = 1252.138 mm^2/m, As2 = 37061.612 mm^2/m, 선정 As(양의 해) = 37061.612 mm^2/m

### 힐 철근량 As 계수
- 수식: A=-phi*fy^2/(2*0.850*fck*b), B=phi*fy*d, C=-Mu
- 변수대입: A=-2.667, B=136170.000, C=-450000000.000, disc=B^2-4AC=13742268900.000
- 결과값: A*As^2 + B*As + C = 0

### 힐 철근량 As 근의공식
- 수식: As = (-B ± sqrt(B^2-4AC)) / (2A)
- 변수대입: As1 = (-136170.000 + sqrt(13742268900.000))/(2*-2.667), As2 = (-136170.000 - sqrt(13742268900.000))/(2*-2.667)
- 결과값: As1 = 3551.733 mm^2/m, As2 = 47512.017 mm^2/m, 선정 As(양의 해) = 47512.017 mm^2/m

### 토우 철근량 As 계수
- 수식: A=-phi*fy^2/(2*0.850*fck*b), B=phi*fy*d, C=-Mu
- 변수대입: A=-2.667, B=136170.000, C=-86383928.571, disc=B^2-4AC=17620840328.571
- 결과값: A*As^2 + B*As + C = 0

### 토우 철근량 As 근의공식
- 수식: As = (-B ± sqrt(B^2-4AC)) / (2A)
- 변수대입: As1 = (-136170.000 + sqrt(17620840328.571))/(2*-2.667), As2 = (-136170.000 - sqrt(17620840328.571))/(2*-2.667)
- 결과값: As1 = 642.466 mm^2/m, As2 = 50421.284 mm^2/m, 선정 As(양의 해) = 50421.284 mm^2/m

## 기준 만족 여부
- 활동: FS_sliding >= 1.500 -> 2.736 적합
- 전도: FS_overturning >= 2.000 -> 8.478 적합
- 지지력: qmax <= 30000.000 -> 54.857 적합
- 무인장: |e|<=B/6 and qmin>=0 -> |e|=0.233, B/6=0.817, qmin=98.714 적합

## 요약
- FS_sliding = 2.736
- FS_overturning = 8.478
- qmax = 54.857 kPa
- qmin = 98.714 kPa
- As_stem = 37061.612 mm^2/m
- As_heel = 47512.017 mm^2/m
- As_toe = 50421.284 mm^2/m