# Turning webcam hand motion into reliable PC control

*Curzor research note, December 2026. Scope: what robotics and hand-tracking research teaches Curzor about capturing hand movement from one webcam with MediaPipe Hand Landmarker (21 landmarks per hand, up to 2 hands). This is a research document; it proposes no code changes now. Numbers in square brackets refer to the source list at the end. Text marked **Our inference** or **Recommendation** is our own design reasoning, not a research finding.*

## Answer in brief

A single webcam cannot capture "every hand movement" at measurement quality, but it can capture the movements that matter for PC control. MediaPipe gives 21 landmarks per hand in normalised image coordinates, a relative depth value (z) measured from the wrist, and 21 "world" landmarks in metres centred on the hand [1][2]. None of these outputs gives the distance from the camera to the hand. When one webcam is compared with marker motion capture, individual joint angles are off by **22.5° RMSE on average**, and by more than 40° at the ring PIP joint [14]. Grip force is not visible at all [16]. What *is* reliable are coarse, high-contrast signals: where the palm is in the image (relative motion), whether thumb and fingertip touch (with hysteresis), whether the hand is open, closed or pointing, roughly how the palm is rotated, and fast whole-hand movements. Robot teleoperation systems built on the same MediaPipe model (AnyTeleop, ACE, dex-retargeting) use the same recipe: a canonical wrist frame, fingertip *vectors* instead of joint angles, hand-size scaling, pinch hysteresis, smoothing, and pausing when tracking is lost [18][19][24]. HCI research adds relative mapping with a clutch, speed-adaptive filtering, a small and distinct gesture set, hold-time debouncing against false triggers, and low arm positions against fatigue [36][40][47]. Curzor v1.0 already follows most of this. The main new lessons for Phases B–E are: validate the weaker pinches (thumb to ring and pinky), drive the knob from palm roll with detents, treat swipes as discrete gestures with a "no gesture" class, build Phase C's pose features in a wrist-centred frame, and set realistic expectations for mid-air typing (about 10–22 words per minute in studies) [52][53].

## 1. What a webcam can measure from 21 landmarks

Landmarks are numbered 0 (wrist) to 20, four per finger, and the thumb has no DIP joint [5]. MediaPipe's pipeline runs a palm detector and then a landmark model on the cropped hand. In VIDEO mode the box from the previous frame is reused, and the palm detector runs again only when tracking or presence is lost [1]. VIDEO mode (`detect_for_video()`) blocks and needs timestamps that always increase; LIVE_STREAM mode drops frames when busy [2]. Handedness refers to the person's real hand, so a mirrored (selfie) image swaps the Left/Right labels [1]. The published accuracy is 2D only. The error is measured as a share of palm size (MNAE): **10.09%** averaged over 14 geographic regions and **5.08%** over six skin types. Error is lowest near the palm and knuckles and highest at the fingertips [6]. The relative depth (z) was learned **only from synthetic images** [7], and Google publishes no 3D or jitter figure [1][6].

The human hand is usually modelled with about **27 degrees of freedom (DoF)**: 6 for the wrist frame and about 21 for the fingers. Finger knuckles (MCP) bend and spread (2 DoF each), the other finger joints only bend (1 DoF each), and the thumb base (CMC) is the hardest joint to model [8]. The MANO hand model, used by most 3D hand research, has 15 hand joints plus one global rotation [9]. **Our inference:** from 21 landmarks you can compute 14 bending angles, finger spread, thumb-opposition proxies and a full palm rotation. You cannot compute the twist of individual finger bones or wrist bending relative to the forearm, because the forearm is not tracked.

| Signal | How to compute from landmarks | Reliability | Good use |
|---|---|---|---|
| Palm / knuckle position (2D) | Landmark 5 (index MCP), or mean of 0, 5, 9, 13, 17, in image coordinates | High for relative motion | Cursor (relative mapping) |
| Thumb–index aperture | \|4−8\| divided by palm size \|0−9\|, or world-landmark metres | High as a binary state with hysteresis; medium as a continuous value | Click, drag, analogue "gripper" value |
| Thumb to middle / ring / pinky contact | \|4−12\|, \|4−16\|, \|4−20\|, normalised | Medium (middle); lower for ring and pinky (occlusion, little independent tracking) | Bindings (Phase B) |
| Open / fist / point poses | Fingertip-to-wrist vs knuckle-to-wrist distances, or summed bending | High | Clutch, pause, mode gates |
| Whole-hand closure ("squeeze") | Mean fingertip-to-palm distance, normalised | Medium | Grab; squeeze defined as closing, not force |
| Finger spread (abduction) | Angle between neighbouring proximal bones (e.g. 5→6 vs 9→10) | Medium | Pose feature |
| Individual joint angles | Angle between consecutive bone vectors, world landmarks | Low (22.5° RMSE) | Coarse states only, not continuous control |
| Palm rotation (roll/pitch/yaw) | Palm normal = cross(5−0, 17−0), plus the 0→9 direction | Medium; low when the palm is edge-on | Knob, confidence gating |
| Velocity | Differentiate filtered position using real frame timestamps | Medium | Swipes, pointer acceleration |
| Acceleration | Second derivative | Low (noise is amplified) | Onset detection only |
| Push toward camera | Change in apparent palm size in pixels | Low (mixed up with rotation) | Later/research only |
| Absolute depth, grip force | Not available | None | Do not use |

The geometry in the "how to compute" column is standard vector maths described in the notes; the reliability ratings combine the validation numbers in Section 2 with **our inference**. Accuracy of single-webcam joint angles also falls with speed: the correlation with motion capture dropped from 0.55 at 0.5 Hz movement to 0.36 at 1.5 Hz [14]. Velocity therefore works best for large, fast whole-hand movements, not for fine finger motion.

## 2. What a webcam cannot do

**Force.** Grip force, touch pressure and finger stiffness cannot be seen. The only camera method in the notes estimates fingertip force from fingernail colour. It reached **5–10% accuracy up to 10 N**, often saturating above about 4–8 N. It needed a camera imaging a 4 × 3 cm area, an LED dome for even light, a fingertip pressed on a sensor with the arm restrained, and calibration for each person [16]. That is far from a desk webcam. A "squeeze" in Curzor must therefore mean the aperture closing, or a closed hand being held, and never "pressing harder". Motor-control research describes the precision grip in exactly this way, as the thumb–index distance [27].

**Absolute depth.** Image z is relative to the wrist, and world landmarks are centred on the hand, so neither gives camera distance [1][2]. AnyTeleop, which uses MediaPipe, needed an extra network to estimate wrist position from RGB and states that this "has a larger error than depth camera" [18]. ACE mounted its webcams on an exoskeleton partly because vision-only wrist pose "can also be inaccurate and noisy" [24]. **Our inference:** a "push toward the screen" can only be estimated from the change in apparent hand size, and turning the hand changes that size too.

**Fine joint angles.** With one webcam and MediaPipe, joint-angle RMSE averaged **22.5°** against an 11-camera Vicon system (Leap Motion 2: 14.8°). PIP joints were worst, above 40° for the ring finger; spreading (abduction) was 8.2° [14]. With **four** webcams and triangulation, the error was still **10.9° ± 7.8°**, and the thumb MCP was the worst joint at 27.3° [15]. Benchmark figures such as WiLoR's 5.5 mm on FreiHAND are measured after removing scale, rotation and position, so they say nothing about absolute accuracy [11].

**Occluded fingers.** Small movements of fingers the person was *not* told to move were essentially not tracked (correlation r = 0.12) [14]. Google's model card lists heavy self-occlusion, blur, low light and camera noise as causes of higher error, and puts gloves and hands holding objects out of scope [6]. Teleoperation papers report the same weak spots: a hand perpendicular to the camera (AnyTeleop) or a palm parallel to it (Robotic Telekinesis) [18][21]. Even the best mesh model gets worse when objects hide the hand: from 5.5 mm to 7.5 mm [11].

**Speed and frame rate.** **Our calculation:** at 30 fps a hand moving at 1 m/s moves about 3.3 cm between frames, and anything that oscillates faster than 15 Hz cannot be resolved. AnyTeleop reports that fast motion causes tracking loss; the system pauses, detects the hand again, and asks the operator to slow down [18].

## 3. What robot teleoperation teaches

Robotics solves a harder version of Curzor's problem: turning a noisy human hand into precise commands for a machine. Four systems in the notes use MediaPipe or similar trackers, and their shared choices transfer directly.

**AnyTeleop** (RSS 2023) gets 21 finger keypoints from MediaPipe, which "runs in real time on a CPU". It retargets each frame by matching scaled human keypoint *vectors* to robot vectors, plus a penalty for moving away from the previous output [18]. Hand detection took **26 ± 5 ms** on a desktop and **34 ± 5 ms** on a laptop, and the system was designed for at most 25 Hz. In a piano task, one RGB camera gave **28.1% error**, compared with 12.5% for two RGB-D cameras [18]. Its open-source core, **dex-retargeting** (MIT, v0.5.0, Python ≥3.7 and <3.13), contains the ideas Curzor can reuse [19]:

- a **canonical wrist frame**: subtract the wrist, build axes from landmarks 0, 5 and 9 (a plane fit for the palm normal), and rotate the points into that frame;
- **pinch hysteresis**: a thumb–finger pair locks when it is closer than 0.03 m and releases only above 0.05 m (world-landmark metres);
- a first-order low-pass filter (alpha 0.1) with a `reset()` method for tracking loss.

**DexPilot** (ICRA 2020) introduced the pinch "projection": once the human thumb–finger distance falls below a threshold, the robot is told to close that pinch firmly, with a high weight. This made precision grasps succeed despite noise, but made **releasing unreliable** [20]. That release problem is the reason for dex-retargeting's two-threshold design. DexPilot also found that matching fingertip vectors worked better than matching joint angles, and it rejected outlier frames with a robust median [20].

**ACE** (CoRL 2024) uses MediaPipe on two low-cost webcams at about **27 Hz** and maps hand motion *relative* to a workspace centre with a scale factor (0.5 to 6 tested). Its gripper mode maps thumb–index distance linearly to 0–1 [24]. **Open-TeleVision** (CoRL 2024) uses seven vectors (five wrist-to-fingertip, two thumb-to-finger) and lets a single thumb–index vector open and close a gripper [22]. A 2024 multi-robot MediaPipe system fires pick and release **only on state transitions** to avoid unstable readings [25]. None of these papers describes a deadman switch; their safety work is collision avoidance [23][20].

**Our inference** from this: separate "where the hand is" (cursor, from palm landmarks) from "what the fingers do" (gestures, from vectors in the wrist frame); use thumb–index distance both as a binary click and as an analogue value; and on tracking loss, freeze output, release held buttons, reset filters and require a few stable frames before continuing.

## 4. Taxonomies and datasets: which hand shapes are worth using

The **GRASP taxonomy** lists **33** one-handed grasp types, which reduce to **17** when grasps that differ only in object size or shape are merged. Those 17 cover 83.4% of observed grasp time [26]. Its dimensions are power/intermediate/precision, opposition type (palm, pad, side) and thumb abducted or adducted [26]. **Our inference:** without an object, only the hand configuration is visible. Curzor can use a few clearly different families: fist, cupped hand, tip pinch, tripod (thumb with index and middle) and lateral "key" pinch. Each family should be one pose with a continuous value such as aperture, not several classes split by size.

**Karam & schraefel** classify gestures as deictic (pointing), manipulative (tight coupling to an object), semaphoric (symbols, static or dynamic), gesticulation and sign language [28]. Curzor's plan fits this scheme. Cursor control, knob and two-hand zoom are manipulative; poses and pinches are static semaphores; swipes and $Q/$P shapes are dynamic semaphores. **Our inference:** pointing is the one category the plan does not yet have as a separate mode.

Datasets show what is learnable. **HaGRIDv2** has 1,086,158 images, 33 gestures plus `no_gesture` (including `grabbing` and `grip`), and ships MediaPipe landmarks [29]. **IPN Hand** has 13 PC-style dynamic gestures (pointing, click, double-click, throws, zoom) under CC BY 4.0 [30]. On the SHREC'17 skeleton benchmark (22 joints from a depth camera), the best recent model reaches **97.74%** on 14 classes and **95.37%** on 28 classes, against 88.24% / 81.90% at the 2017 contest [32][33]. The 28-class split separates one-finger and whole-hand versions of the same motion, and accuracy drops there [32]. On NVGesture, **humans** reach only **88.4%** from colour video [34]. **Our inference:** webcam landmarks are noisier than depth-camera skeletons, so expect lower numbers, and prefer dynamic gestures with large, clearly different paths.

Google's canned Gesture Recognizer covers only seven static poses plus `None`; a custom classifier can be bundled with it [35].

## 5. Turning signals into screen, mouse and keyboard control

**Cursor.** Relative mapping with a clutch is much more accurate than absolute "ray" pointing. In Vogel & Balakrishnan's study, sequence errors were **3.5% vs 22.5%** (9.6% vs 56% on the smallest targets), with similar task times. The clutch was a fist, and users compared it to lifting a mouse [36]. Low control-display (CD) gain hurts badly because it forces clutching: clutch time added up to **124%** to movement time. High gain costs little, and pointer acceleration was **3.3% faster** than constant gain [37]. The best mid-air pointing reaches under 3 bits/s, compared with about 4 bits/s for a mouse [38], and one study reported 2.7 vs 4.2 bits/s [39]. Latency is noticed later when the hand is not on the screen (about 97 ms in one inking study) [54], but it still costs in-air pointing an estimated 15–20% of throughput [38].

**Filtering.** The **1€ filter** raises its cutoff frequency with speed. `mincutoff` controls jitter at rest and `beta` controls lag in fast movement. The official tuning starts with beta = 0 and mincutoff ≈ 1 Hz [17]. Vogel & Balakrishnan used the same idea (0.25–5 Hz cutoffs chosen by speed) and placed the click "at the point where the cursor was when the gesture began" [36]. **Our calculation:** a fixed exponential filter with alpha 0.1 at 30 fps has a time constant of about 0.3 s, which is too slow for a pointer.

**Click and pinch.** All platforms use the thumb–index pinch as the main "click" [41][45][46]. Microsoft starts its hand ray at the **centre of the palm** to keep the fingers free for pinch and grab [46]. Meta says to keep microgestures "small and distinct", gate them by context, treat thumb swipes as discrete, avoid mapping thumb position continuously to content, and use index pinch (not thumb tap) for selection [41].

**False actions (the "Midas touch" problem).** Gunslinger reserved the relaxed open hand and the fist as neutral states. Its gestures were falsely detected **4.3%** of the time during conversation; a **250 ms hold filter plus a stricter threshold** cut this to **0.68%** [40]. Soli raised per-gesture accuracy from 86.90% to 92.10% with a filter over time and an explicit "background" class [44]. Ultraleap recommends few, highly distinctive poses with clear visual and audio feedback [43]. Apple reserves hand-roll and palm-up motions for the system and warns against custom rolling gestures and gestures tied to a specific hand [45].

**Continuous signals.** Zhai found that free-moving input works well with *position* control. *Rate* control needs a self-centring device, so with a free hand the user must actively return to neutral [49]. **Recommendation:** map scroll as pinch-drag position control (like touch drag) by default. Use rate control only with a visible neutral point and a dead zone. For the knob, use palm roll *relative to the angle at engagement*, with detents and hysteresis, and "ratchet" (release and grab again) for large ranges. These knob details are our design inference; the notes found no study of knob accuracy with camera tracking.

**Two hands.** Guiard's model says the non-dominant hand sets the frame first and coarsely, and the dominant hand works finer and later [50]. Two-handed input was 15% (experts) to 25% (novices) faster in a navigate-and-select task [51]. This supports Curzor's dominant/helper roles.

**Fatigue.** Consumed Endurance (CE) was lowest (**15.55%**) for a centre plane with a bent arm. Time and error did not show the fatigue difference; the guidance is to favour relative gestures and keep frequent targets low [47]. Meta likewise advises keeping arms close to the body [42]. NICER, a newer model that includes rest, matches perceived effort better (ρ ≈ 0.98) [48].

**Keyboard.** Mid-air keyboards with tracking reach about **16 WPM** with auto-correction. Raw character error was about 9% before correction [52]. Chord typing reached a mean peak of 22.25 WPM [53]. As cited in [52], speech combined with mid-air input reached 28 WPM against 11 WPM without speech.

## 6. Recommendations for Curzor

**What v1.0 already does right (confirmed by research).** Relative mapping with a clutch matches the most accurate freehand method [36]. The 1€ filter is the standard speed-adaptive choice, and the default mincutoff of 1.0 Hz is the documented starting point [17]. Pinch hysteresis normalised by palm size (wrist to middle MCP) follows the same design as dex-retargeting and DexPilot [19][20]. The default steering point `index_knuckle` follows the reason Microsoft uses the palm: it moves little during a pinch [46]. The click-position lock is Vogel & Balakrishnan's rule [36]. The open-palm pause gives a reserved, deliberate stop, which matches platform advice to keep a system-level escape [45]. **Our inference:** Gunslinger treats the *relaxed* open hand as neutral [40], so Curzor's pause should require a clearly spread, held palm.

**Recommendations, by phase.** Each item is our design inference based on the findings above.

- **B — Tuning and gating.** Tune 1€ beta with the official procedure, using recorded sessions [17]. Add speed-dependent gain, since pointer acceleration beat constant gain [37], and keep gain high enough to avoid frequent clutching. Consider a slightly wider pinch gap if release chatter appears: Curzor's 0.25/0.35 ratio (0.71) is narrower than dex-retargeting's 0.03/0.05 m (0.6). Lower gesture confidence when the palm normal is edge-on [18][21]. On hand loss, release held buttons and keys, then reset the filters [19].
- **B — Eight pinches.** Test thumb–ring and thumb–pinky first against the 95% bar, because ring-finger tracking and uninstructed fingers are the weakest signals [14]. Fire actions on transitions only [25]. Give each pinch a separate visual cue [43].
- **B — Roles and menu.** Make dominant/helper roles mirrorable, not tied to Left/Right [45], and handle selfie mirroring of handedness labels [1]. Make the helper's 0.6 s open-hand menu hold clearly different from the open-palm pause, for example by role.
- **B — Motion gestures.** Swipes are discrete events with a "no gesture" class and voting over time [41][44]. Use large paths and support reversing the direction [34][41]. Keep large arm swipes for rare actions such as presenter next/previous, because of fatigue [47].
- **B — Acceptance testing.** Measure false actions during 10 minutes each of typing, talking with hand movement, and drinking, as Gunslinger did [40]. Report a confusion matrix that includes "none" [44].
- **C — Teach-a-pose.** Compute kNN features in the canonical wrist frame from world landmarks (fingertip vectors, normalised distances), not raw image coordinates or single joint angles [19][20][14]. Ask for several samples per pose. HaGRIDv2's landmarks suit pre-training or test data, but check the licence first [29].
- **D — Text input.** Use the on-screen keyboard with hover + pinch and click-position lock, together with word prediction or auto-correction [52]. Set the expectation at about 10–20 WPM [52]. Treat air-writing as a spike only; the notes contain no webcam accuracy data for it.
- **E — Polish.** Dwell click as a one-hand alternative, which the CE guidelines suggest [47]. Add a fatigue hint from time spent with the hand high in the frame (an unvalidated proxy) [47][48].
- **Later/research.** Push-to-click from palm-size change; thumb sliding along the index finger as a slider (as in Soli [44]; webcam reliability not verified); heavier mesh models (Section 7).

| Phase | Gesture | Signal used | Why it is reliable enough |
|---|---|---|---|
| A (done) | Move, pinch click/drag, scroll, clutch fist, open-palm pause | Palm position, thumb–index aperture, open/fist | High-contrast states with hysteresis [36][19] |
| B | Thumb–index and thumb–middle pinch bindings | Normalised fingertip distance | Large, visible contact [19] |
| B | Thumb–ring / thumb–pinky pinches | Same | Medium: validate first [14] |
| B | Knob (volume/brightness) | Palm roll relative to engagement, detents | Medium; avoid edge-on palm [18][45] |
| B | Swipe left/right/up/down | Filtered palm velocity, discrete | Large paths; "none" class [34][44] |
| B | Two-hand pinch zoom/rotate | Distance and angle between the two pinch points | Platform standard [45] |
| B | Helper-hand open hold → radial menu | Open pose held 0.6 s | Hold filter cuts false triggers [40] |
| C | Taught static poses (fist, cupped, tripod, key pinch, point) | Wrist-frame features, kNN | Distinct grasp families [26][29] |
| C | Air-drawn $Q/$P shapes | Index-tip path while a pinch is held | Dynamic semaphore [28] |
| D | Keyboard hover + pinch | Cursor + pinch, position lock | Reuses A signals [52] |
| E | Dwell click | Cursor held still | One-arm alternative [47] |
| Later | Push, thumb slider, per-joint control | Depth proxy, fine finger motion | Low reliability [14][1] |

## 7. Licences

MediaPipe is **Apache-2.0** (v1.3.0 on PyPI with Windows wheels) and its model card is Apache-2.0 [3][4][6]. dex-retargeting is **MIT**, so its ideas or code can be reused with attribution, but its dependencies are heavy and robot-specific [19]. Open-TeleVision and ACE are Apache-2.0; Bunny-VisionPro is MIT [22][23][24]. Higher-accuracy mesh models are not usable in a shipped product: HaMeR's code is MIT but needs the **MANO** model, whose licence **forbids commercial use** [13][10], and **WiLoR** weights are **CC BY-NC-ND 4.0** [12]. Datasets: HaGRID is a "variant of" CC BY-SA 4.0, and whether that variant adds a non-commercial clause is **not verified** [29]. IPN Hand is CC BY 4.0 [30]. Jester is research-use only [31]. Licences for SHREC'17/DHG, NVGesture and EgoGesture are **not verified**.

## Conclusion

The robotics literature turns "capture every hand movement" into a different goal: capture a few *robust* signals and make the mapping forgiving. Teleoperation systems with far better sensors still use pinch projection, hysteresis, relative frames and pauses on tracking loss, because raw finger angles are not trustworthy. For Curzor, the main risk is no longer whether a gesture *can* be detected. It is whether it fires when the user did not mean it. The Phase B acceptance target of ≤1 false action per 10 minutes is the metric to design around, and hold filters, neutral poses, transition-only firing and a "none" class are the tools to meet it.

The largest open question is evidence specific to webcams. Every throughput, fatigue and typing number above comes from Leap Motion, Vicon or depth-camera studies, and the notes found no published study of MediaPipe jitter, failure rate against speed or light, or webcam Fitts throughput. Curzor's own test recordings will therefore be the most valuable data it can collect.

## Sources

1. Google, "Hand landmarks detection guide" (MediaPipe Hand Landmarker). https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker
2. Google, "Hand landmarks detection guide for Python". https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker/python
3. PyPI, `mediapipe` 1.3.0 (Apache 2.0; win_amd64/win_arm64 wheels, 2026-12-03). https://pypi.org/pypi/mediapipe/json
4. google-ai-edge/mediapipe LICENSE (Apache License 2.0). https://raw.githubusercontent.com/google-ai-edge/mediapipe/master/LICENSE
5. MediaPipe `hand_landmarker.py` (HandLandmark enum, option defaults). https://raw.githubusercontent.com/google-ai-edge/mediapipe/master/mediapipe/tasks/python/vision/hand_landmarker.py
6. Model card "Hand Tracking (Lite/Full) with Fairness", Oct 2021, Apache-2.0. https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full
7. Zhang, Bazarevsky, Vakunov, Tkachenka, Sung, Chang, Grundmann, "MediaPipe Hands: On-device Real-time Hand Tracking", CVPR 2020 Workshop, arXiv:2006.10214. https://arxiv.org/pdf/2006.10214
8. Erol, Bebis, Nicolescu, Boyle, Twombly, "Vision-based hand pose estimation: A review", CVIU 108 (2007) 52–73. https://www.cse.unr.edu/~bebis/handposerev.pdf
9. Romero, Tzionas, Black, "Embodied Hands: Modeling and Capturing Hands and Bodies Together" (MANO), ACM ToG 36(6), 2017. https://arxiv.org/abs/2201.02610
10. MANO licence (non-commercial only). https://mano.is.tue.mpg.de/license.html
11. Potamias, Zhang, Deng, Zafeiriou, "WiLoR: End-to-end 3D Hand Localization and Reconstruction in-the-wild", arXiv:2409.12259v2. https://arxiv.org/pdf/2409.12259
12. WiLoR README and license.txt (CC BY-NC-ND 4.0). https://raw.githubusercontent.com/rolpotamias/WiLoR/main/README.md ; https://github.com/rolpotamias/WiLoR/blob/main/license.txt
13. Pavlakos et al., "Reconstructing Hands in 3D with Transformers" (HaMeR), CVPR 2024; code licence MIT, requires MANO. https://openaccess.thecvf.com/content/CVPR2024/html/Pavlakos_Reconstructing_Hands_in_3D_with_Transformers_CVPR_2024_paper.html ; https://raw.githubusercontent.com/geopavlakos/hamer/main/LICENSE.md
14. Sprague, Vogel, Williams, Wolf, Kamper, "Evaluation of Commercial Camera-Based Solutions for Tracking Hand Kinematics", Sensors 2025, 25(18):5716, DOI 10.3390/s25185716. https://pmc.ncbi.nlm.nih.gov/articles/PMC12473350
15. Maggioni, Azevedo-Coste, Durand, Bailly, "Optimisation and Comparison of Markerless and Marker-Based Motion Capture Methods for Hand and Finger Movement Analysis", Sensors 2025, 25(4):1079. https://pmc.ncbi.nlm.nih.gov/articles/PMC11858933/
16. Sun, Hollerbach, Mascaro, "Predicting Fingertip Forces by Imaging Coloration Changes in the Fingernail and Surrounding Skin", IEEE TBME 55(10), 2008. https://rpal.cse.usf.edu/products/tbme08.pdf
17. Casiez, Roussel, Vogel, "1€ Filter: A Simple Speed-based Low-pass Filter for Noisy Input in Interactive Systems", CHI 2012, DOI 10.1145/2207676.2208639. https://gery.casiez.net/1euro/
18. Qin et al., "AnyTeleop: A General Vision-Based Dexterous Robot Arm-Hand Teleoperation System", RSS XIX (2023), DOI 10.15607/RSS.2023.XIX.015. https://www.roboticsproceedings.org/rss19/p015.html ; https://arxiv.org/html/2307.04577v3
19. dex-retargeting (MIT, Yuzhe Qin 2023; PyPI v0.5.0, 2025-04-05, Requires-Python >=3.7,<3.13). https://github.com/dexsuite/dex-retargeting ; https://pypi.org/project/dex-retargeting/ ; optimizer.py, retargeting_config.py, optimizer_utils.py, example/vector_retargeting/single_hand_detector.py in the same repo
20. Handa et al., "DexPilot: Vision Based Teleoperation of Dexterous Robotic Hand-Arm System", ICRA 2020, arXiv:1910.03135. https://research.nvidia.com/publication/2020-05_dexpilot-vision-based-teleoperation-dexterous-robotic-hand-arm-system ; https://ar5iv.labs.arxiv.org/html/1910.03135
21. Sivakumar, Shaw, Pathak, "Robotic Telekinesis: Learning a Robotic Hand Imitator by Watching Humans on YouTube", RSS XVIII (2022). https://roboticsproceedings.org/rss18/p023.html
22. Cheng, Li, Yang, Yang, Wang, "Open-TeleVision", CoRL 2024, PMLR 270:2729–2749; repo Apache-2.0. https://proceedings.mlr.press/v270/cheng25b.html ; https://github.com/OpenTeleVision/TeleVision/blob/main/LICENSE
23. Ding et al., "Bunny-VisionPro", arXiv:2407.03162 (venue not verified); repo MIT. https://arxiv.org/html/2407.03162v1 ; https://github.com/Dingry/BunnyVisionPro/blob/main/LICENSE
24. Yang et al., "ACE: A Cross-platform and visual-Exoskeletons System for Low-Cost Dexterous Teleoperation", CoRL 2024, PMLR 270:4895–4911; repo Apache-2.0. https://proceedings.mlr.press/v270/yang25d.html ; https://github.com/ACETeleop/ACETeleop/blob/main/LICENSE
25. Zick, Martinelli, de Oliveira, Kalempa, "Teleoperation system for multiple robots with intuitive hand recognition interface", 2024, DOI 10.1038/s41598-024-80898-x. https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11618356/
26. Feix, Romero, Schmiedmayer, Dollar, Kragic, "The GRASP Taxonomy of Human Grasp Types", IEEE THMS 46(1):66–77, 2016, DOI 10.1109/THMS.2015.2470657. https://www.eng.yale.edu/grablab/pubs/Feix_THMS2016.pdf
27. Smeets, van der Kooij, Brenner, "A review of grasping as the movements of digits in space", J Neurophysiol 122:1578–1597, 2019, DOI 10.1152/jn.00123.2019. https://personal.fbw.vu.nl/~jsmeets/2019/Grasp_review-JNP19.pdf
28. Karam, schraefel, "A Taxonomy of Gestures in Human Computer Interactions", University of Southampton, 2005. https://eprints.soton.ac.uk/261149
29. HaGRID / HaGRIDv2 (licence: variant of CC BY-SA 4.0; exact terms not verified). https://github.com/hukenovs/hagrid
30. IPN Hand dataset (CC BY 4.0). https://gibranbenitez.github.io/IPN_Hand
31. Jester dataset (Qualcomm; research-use licence). https://www.qualcomm.com/developer/software/jester-dataset
32. De Smedt et al., SHREC'17 3D hand gesture recognition track, 2017. https://diglib7.eg.org/bitstream/handle/10.2312/3dor20171049/033-038.pdf
33. Cui et al., DSTSA-GCN, arXiv:2501.12086. https://arxiv.org/pdf/2501.12086
34. MVTN paper (NVGesture and Briareo results), arXiv:2409.03890. https://arxiv.org/pdf/2409.03890
35. Google, MediaPipe Gesture Recognizer guide. https://developers.google.com/edge/mediapipe/solutions/vision/gesture_recognizer
36. Vogel, Balakrishnan, freehand pointing on large displays, UIST 2005. https://www.dgp.toronto.edu/public_user/ravin/papers/uist2005_distantpointing.pdf
37. Casiez, Vogel, Balakrishnan, Cockburn, "The Impact of Control-Display Gain on User Performance in Pointing Tasks", Human–Computer Interaction 23:215–250, 2008. https://gwern.net/doc/design/2008-casiez.pdf
38. Brown, Stuerzlinger, Mendonça Filho, in-air pointing study with Leap Motion (venue not verified). https://vvise.iat.sfu.ca/user/data/papers/inairpointing.pdf
39. Bachmann, Weichert, Rinkenauer, Sensors 15(1):214, 2015. https://www.mdpi.com/1424-8220/15/1/214
40. Liu, Nancel, Vogel, "Gunslinger", UIST 2015. https://www.lri.fr/~anab/teaching/evaluation/papers/gunslinger.pdf
41. Meta, "Design: microgestures". https://developers.meta.com/horizon/design/design-microgestures/
42. Meta, "Design: hands". https://developers.meta.com/horizon/design/hands/
43. Ultraleap, XR guidelines: hand poses. https://docs.ultraleap.com/xr-guidelines/Interactions/hand_poses.html
44. Lien et al., Soli, ACM TOG 35(4) Art. 142 (SIGGRAPH 2016). https://modernmobile.cs.washington.edu/docs/soli.pdf
45. Apple, Human Interface Guidelines: Gestures. https://developer.apple.com/design/human-interface-guidelines/gestures.md
46. Microsoft, "Point and commit with hands" (HoloLens 2 / MRTK). https://learn.microsoft.com/en-us/windows/mixed-reality/design/point-and-commit
47. Hincapié-Ramos, Guo, Moghadasian, Irani, "Consumed Endurance: A Metric to Quantify Arm Fatigue of Mid-Air Interactions", CHI 2014. https://www.lri.fr/~anab/teaching/evaluation/papers/consumed-endurance.pdf
48. Li et al., NICER, ACM TOG, DOI 10.1145/3658230, arXiv:2406.08875. https://arxiv.org/html/2406.08875v1
49. Zhai, "User Performance in Relation to 3D Input Device Design". https://www.dgp.toronto.edu/public_user/BillBuxton/SIGGRAPHQ/shumin
50. Guiard, kinematic chain model, J. Motor Behavior 19:486–517, 1987. https://web-archive.southampton.ac.uk/cogprints.org/625/1/jmb_87.html
51. Buxton, Myers, two-handed input study, CHI 1986. https://billbuxton.com/2hands.html
52. Adhikary, Vertanen, mid-air keyboards study, DOI 10.1007/978-3-030-85610-6_9. https://www.keithv.com/pub/midair/adhikary-midair-keyboards.pdf
53. Sridhar, Feit, Theobalt, Oulasvirta, mid-air chord typing, CHI 2015. https://handtracker.mpi-inf.mpg.de/projects/HandDexterity/content/AirType_CHI2015.pdf
54. Annett et al., latency perception study, GI 2014. https://sites.ualberta.ca/~wfb/publications/C-2014-GI-Latency.pdf
