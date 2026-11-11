(* BTWAVE-P0 Independent Wolfram Oracle (aien-train, native/btwave/).
   Submitted verbatim to hosted WolframLanguageEvaluator (agenttools.wolfram.com MCP).
   Independently specifies and verifies:
   1. 32-trit SWAR packed balanced-ternary algebra and M=6 toroidal lattice [-364, 364] (729 states).
   2. Constructive 3-trit (3^3 = 27 > 16) hypercube witness (16/16) vs NL1 binary hyperplane bounds (14, 15).
   3. Orthogonal H16 Walsh-Hadamard ternary wave spreading (d_H = 8), 0..3 error correction, 4-flip refusal.
   4. FIPS 180-4 SHA-256 work-receipt chain, VMAX=65536 signed-64 overflow ceiling, and Give-Before-Take ledger.
   5. Canonical deterministic stdout trace and its SHA-256 digest. *)
Module[
  {
    mask32 = 2^32 - 1, m64 = 2^64,
    packTrits, unpackTrits, t32Neg, t32Mul, t32Dot, t32Pow,
    bt6Enc, bt6Dec, bt6Tor,
    hc3Enc, hc3Dec,
    h16Enc, h16Dec, flipLane, eraseLane,
    jobWave, wBank, waveSum, waveEval,
    le8, rd64le, sha256Bytes,
    uSamples, bt6Lines, bij729, darkZero, zeroCnt, negSym729, totPow, torOk,
    vecA, vecB, wA, wB, swarLine,
    hc3Pairs, hc3Ok, cFirst, cZero, cLast, hc3Oob, hc3Line,
    centralR3, affineR3,
    cw32, h16Dists, ok0, ok1, ok2, ok3, mid4, refuse4, h16Line,
    abcHashBytes, abcHi64, shaLine,
    cases, ep, contrib, extract, chain, givesOk, takesOk, refusals,
    invOk, ldgLines, cid, row, op, reqEp, workU, takeU, sc, sym, mode,
    rxLo, decSym, jw, yVal, msg56, expRcpt, rxRcpt, anc, status, respY,
    endLine, traceLines, traceStr, traceSha, ovfSums, ovfSym0Sum
  },
  packTrits[trits_List] := Module[{pos = 0, neg = 0},
    Do[
      If[trits[[i]] == 1, pos = BitOr[pos, BitShiftLeft[1, i - 1]]];
      If[trits[[i]] == -1, neg = BitOr[neg, BitShiftLeft[1, i - 1]]],
      {i, Length[trits]}
    ];
    BitOr[BitShiftLeft[pos, 32], neg]
  ];
  unpackTrits[w_Integer, n_Integer : 32] := Module[
    {pos = BitShiftRight[w, 32], neg = BitAnd[w, mask32]},
    Table[BitAnd[BitShiftRight[pos, i], 1] - BitAnd[BitShiftRight[neg, i], 1], {i, 0, n - 1}]
  ];
  t32Neg[w_Integer] := BitOr[BitShiftLeft[BitAnd[w, mask32], 32], BitAnd[BitShiftRight[w, 32], mask32]];
  t32Mul[wa_Integer, wb_Integer] := Module[
    {ws = t32Neg[wb], ab, as, p, n},
    ab = BitAnd[wa, wb];
    as = BitAnd[wa, ws];
    p = BitOr[BitAnd[BitShiftRight[ab, 32], mask32], BitAnd[ab, mask32]];
    n = BitOr[BitAnd[BitShiftRight[as, 32], mask32], BitAnd[as, mask32]];
    BitOr[BitShiftLeft[p, 32], n]
  ];
  t32Dot[wa_Integer, wb_Integer] := Module[{m = t32Mul[wa, wb]},
    DigitCount[BitAnd[BitShiftRight[m, 32], mask32], 2, 1] - DigitCount[BitAnd[m, mask32], 2, 1]
  ];
  t32Pow[wa_Integer] := DigitCount[BitOr[BitAnd[BitShiftRight[wa, 32], mask32], BitAnd[wa, mask32]], 2, 1];

  bt6Enc[u_Integer] := packTrits[Reverse[IntegerDigits[u + 364, 3, 6]] - 1];
  bt6Dec[w_Integer] := Total[unpackTrits[w, 6] * (3^Range[0, 5])];
  bt6Tor[u_Integer, v_Integer] := Mod[u + v + 364, 729] - 364;

  uSamples = {-364, -243, -40, -1, 0, 1, 40, 243, 364};
  bt6Lines = Table[
    Module[{w = bt6Enc[u], p, n},
      p = BitAnd[BitShiftRight[w, 32], mask32];
      n = BitAnd[w, mask32];
      "BT6 " <> ToString[u] <> " " <> ToString[p] <> " " <> ToString[n] <> " " <>
      ToString[bt6Dec[w]] <> " " <> ToString[bt6Dec[t32Neg[w]]] <> " " <> ToString[t32Pow[w]]
    ],
    {u, uSamples}
  ];
  bij729 = Count[Range[-364, 364], u_ /; bt6Dec[bt6Enc[u]] == u];
  negSym729 = Count[Range[-364, 364], u_ /; bt6Enc[-u] == t32Neg[bt6Enc[u]]];
  darkZero = (bt6Enc[0] == 0 && t32Pow[bt6Enc[0]] == 0);
  zeroCnt = Count[Range[-364, 364], u_ /; t32Pow[bt6Enc[u]] == 0];
  totPow = Total[t32Pow[bt6Enc[#]] & /@ Range[-364, 364]];
  torOk = (bt6Tor[364, 1] == -364 && bt6Tor[-364, -1] == 364 && AllTrue[Range[-364, 364], bt6Tor[#, - #] == 0 &]);

  vecA = Table[Mod[i, 3] - 1, {i, 0, 31}];
  vecB = Table[Mod[2*i + 1, 3] - 1, {i, 0, 31}];
  wA = packTrits[vecA];
  wB = packTrits[vecB];
  swarLine = "SWAR32 " <> ToString[BitShiftRight[wA, 32]] <> " " <> ToString[BitAnd[wA, mask32]] <> " " <>
    ToString[BitShiftRight[wB, 32]] <> " " <> ToString[BitAnd[wB, mask32]] <> " " <>
    ToString[t32Dot[wA, wB]] <> " " <> ToString[t32Dot[wA, wA]] <> " " <>
    ToString[t32Dot[wB, wB]] <> " " <> ToString[t32Pow[t32Mul[wA, wB]]];

  hc3Enc[m_Integer] := packTrits[Reverse[IntegerDigits[m + 6, 3, 3]] - 1];
  hc3Dec[w_Integer] := Module[{u = Total[unpackTrits[w, 3] * {1, 3, 9}]},
    If[u < -7 || u > 8, 99, u + 7]
  ];
  hc3Pairs = Table[{m, hc3Dec[hc3Enc[m]]}, {m, 0, 15}];
  hc3Ok = Count[hc3Pairs, {m_, m_}];
  cFirst = hc3Enc[0];
  cZero = hc3Enc[7];
  cLast = hc3Enc[15];
  hc3Oob = hc3Dec[7];
  hc3Line = "HC3 " <> ToString[hc3Ok] <> " " <>
    ToString[BitShiftRight[cFirst, 32]] <> " " <> ToString[BitAnd[cFirst, mask32]] <> " " <>
    ToString[BitShiftRight[cZero, 32]] <> " " <> ToString[BitAnd[cZero, mask32]] <> " " <>
    ToString[BitShiftRight[cLast, 32]] <> " " <> ToString[BitAnd[cLast, mask32]] <> " " <>
    ToString[hc3Oob];
  centralR3 = 2 * Sum[Binomial[3, k], {k, 0, 2}];
  affineR3 = Sum[Binomial[4, k], {k, 0, 3}];

  h16Enc[sym_Integer] := Module[{r = BitAnd[sym, 15], pol = BitShiftRight[sym, 4], tr},
    tr = Table[If[BitXor[BitAnd[DigitCount[BitAnd[r, c], 2, 1], 1], pol] == 0, 1, -1], {c, 0, 15}];
    packTrits[tr]
  ];
  cw32 = Table[h16Enc[s], {s, 0, 31}];
  h16Dists = Flatten[Table[
    HammingDistance[unpackTrits[cw32[[i]], 16], unpackTrits[cw32[[j]], 16]],
    {i, 1, 32}, {j, i + 1, 32}
  ]];
  h16Dec[rx_Integer] := Module[{bestD = 99, bestS = -1, ties = 0, prod, matches, d},
    Do[
      prod = t32Mul[rx, cw32[[s + 1]]];
      matches = DigitCount[BitAnd[BitShiftRight[prod, 32], 65535], 2, 1];
      d = 16 - matches;
      If[d < bestD,
        bestD = d; bestS = s; ties = 1,
        If[d == bestD, ties = ties + 1]
      ],
      {s, 0, 31}
    ];
    If[bestD <= 3 && ties == 1, bestS, -1]
  ];
  flipLane[w_Integer, c_Integer] := Module[{bit = BitShiftLeft[1, c], p, n, bp, bn},
    p = BitAnd[BitShiftRight[w, 32], mask32];
    n = BitAnd[w, mask32];
    bp = BitAnd[p, bit];
    bn = BitAnd[n, bit];
    p = BitOr[BitAnd[p, mask32 - bit], bn];
    n = BitOr[BitAnd[n, mask32 - bit], bp];
    BitOr[BitShiftLeft[p, 32], n]
  ];
  eraseLane[w_Integer, c_Integer] := Module[{bit = BitShiftLeft[1, c], p, n},
    p = BitAnd[BitShiftRight[w, 32], mask32 - bit];
    n = BitAnd[w, mask32 - bit];
    BitOr[BitShiftLeft[p, 32], n]
  ];

  ok0 = Count[Range[0, 31], s_ /; h16Dec[h16Enc[s]] == s];
  ok1 = Sum[Boole[h16Dec[flipLane[h16Enc[s], c]] == s], {s, 0, 31}, {c, 0, 15}];
  ok2 = Sum[Boole[h16Dec[Fold[flipLane, h16Enc[5], pr]] == 5], {pr, Subsets[Range[0, 15], {2}]}] +
        Sum[Boole[h16Dec[Fold[flipLane, h16Enc[21], pr]] == 21], {pr, Subsets[Range[0, 15], {2}]}] +
        Sum[Boole[h16Dec[Fold[eraseLane, h16Enc[5], pr]] == 5], {pr, Subsets[Range[0, 15], {2}]}];
  ok3 = Sum[Boole[h16Dec[Fold[flipLane, h16Enc[13], tr]] == 13], {tr, Subsets[Range[0, 15], {3}]}] +
        Sum[Boole[h16Dec[Fold[eraseLane, h16Enc[13], tr]] == 13], {tr, Subsets[Range[0, 15], {3}]}];
  mid4 = Subsets[{1, 3, 5, 7, 9, 11, 13, 15}, {4}];
  refuse4 = Sum[Boole[h16Dec[Fold[flipLane, h16Enc[0], q]] == -1], {q, mid4}];
  h16Line = "H16 " <> ToString[ok0] <> " " <> ToString[ok1] <> " " <>
    ToString[ok2] <> " " <> ToString[ok3] <> " " <> ToString[refuse4];

  jobWave[sym_Integer] := Module[{lo = h16Enc[sym], hi = h16Enc[BitXor[sym, 21]], p, n},
    p = BitOr[BitAnd[BitShiftRight[lo, 32], 65535], BitShiftLeft[BitAnd[BitShiftRight[hi, 32], 65535], 16]];
    n = BitOr[BitAnd[lo, 65535], BitShiftLeft[BitAnd[hi, 65535], 16]];
    BitOr[BitShiftLeft[p, 32], n]
  ];
  wBank = Table[packTrits[Table[Mod[3*r + i + 1, 3] - 1, {i, 0, 31}]], {r, 0, 3}];
  waveSum[jw_Integer] := Module[{ds = Table[t32Dot[wBank[[r + 1]], jw], {r, 0, 3}]},
    ds[[1]] + 3*ds[[2]] + 9*ds[[3]] + 27*ds[[4]]
  ];
  waveEval[jw_Integer, s_Integer] := s * waveSum[jw];
  ovfSums = Table[{s, waveSum[jobWave[s]]}, {s, 0, 31}];
  ovfSym0Sum = waveSum[jobWave[0]];

  le8[u_Integer] := Reverse[IntegerDigits[Mod[u, m64], 256, 8]];
  rd64le[bs_List] := FromDigits[Reverse[bs[[1 ;; 8]]], 256];
  sha256Bytes[bs_List] := Normal[Hash[ByteArray[bs], "SHA256", "ByteArray"]];

  abcHashBytes = sha256Bytes[{97, 98, 99}];
  abcHi64 = FromDigits[abcHashBytes[[1 ;; 8]], 256];
  shaLine = "SHA " <> ToString[abcHi64];

  (* 16 ledger events: {op, reqEp, work, take, scale, sym, mode}
     modes: 0=normal, 1=4-flip tie on lo16, 2=dark upper16 spoof, 3=forged sha256 bit,
            4=3-flip recoverable noise on lo16, 5=bad chain anchor on TAKE *)
  cases = {
    {2, 1,  0, 10,     2,  3, 0},
    {1, 1, 50,  0,     3,  5, 0},
    {3, 2, 10,  0,     1,  1, 0},
    {1, 1, 20,  0,     1,  1, 0},
    {1, 2,  0,  0,     1,  1, 0},
    {1, 2, 30,  0,     2,  0, 1},
    {1, 2, 30,  0,     2,  0, 2},
    {1, 2, 30,  0, 70000,  2, 0},
    {1, 2, 30,  0,     2,  4, 3},
    {1, 2, 40,  0,    -4, 13, 4},
    {2, 3,  0, 35,     5,  9, 0},
    {2, 4,  0,  0,     1,  9, 0},
    {2, 4,  0, 60,     2,  9, 0},
    {2, 4,  0, 25,     2,  9, 5},
    {2, 4,  0, 55,    -2, 21, 0},
    {2, 5,  0,  1,     1,  2, 0}
  };

  ep = 0; contrib = 0; extract = 0; chain = ConstantArray[0, 32];
  givesOk = 0; takesOk = 0; refusals = 0; invOk = True;
  ldgLines = {};

  For[cid = 0, cid < Length[cases], cid++,
    row = cases[[cid + 1]];
    {op, reqEp, workU, takeU, sc, sym, mode} = row;
    status = 0; respY = 0;
    If[op != 1 && op != 2,
      status = -1,
      If[reqEp != ep + 1,
        status = -2,
        If[op == 1,
          If[workU <= 0 || workU > 1000 || takeU != 0,
            status = -3,
            rxLo = h16Enc[sym];
            If[mode == 1, rxLo = Fold[flipLane, rxLo, {1, 3, 5, 7}]];
            If[mode == 4, rxLo = Fold[flipLane, rxLo, {0, 5, 11}]];
            decSym = h16Dec[rxLo];
            If[decSym < 0,
              status = -4,
              jw = If[mode == 2, h16Enc[decSym], jobWave[decSym]];
              If[t32Pow[jw] != 32,
                status = -5,
                If[sc == 0 || Abs[sc] > 65536,
                  status = -6,
                  yVal = waveEval[jw, sc];
                  msg56 = Join[chain, le8[reqEp], le8[jw], le8[yVal]];
                  expRcpt = sha256Bytes[msg56];
                  rxRcpt = expRcpt;
                  If[mode == 3, rxRcpt[[32]] = BitXor[rxRcpt[[32]], 1]];
                  If[rxRcpt =!= expRcpt,
                    status = -7,
                    ep = reqEp;
                    contrib = contrib + workU;
                    chain = expRcpt;
                    givesOk = givesOk + 1;
                    respY = yVal
                  ]
                ]
              ]
            ]
          ],
          (* op == 2: TAKE *)
          If[takeU <= 0 || takeU > 1000 || workU != 0,
            status = -8,
            If[contrib == 0,
              status = -9,
              If[extract + takeU > contrib,
                status = -10,
                If[sc == 0 || Abs[sc] > 65536,
                  status = -6,
                  anc = rd64le[chain];
                  If[mode == 5, anc = BitXor[anc, 1]];
                  If[anc != rd64le[chain],
                    status = -11,
                    jw = jobWave[sym];
                    yVal = waveEval[jw, sc];
                    msg56 = Join[chain, le8[reqEp], le8[takeU], le8[yVal]];
                    chain = sha256Bytes[msg56];
                    ep = reqEp;
                    extract = extract + takeU;
                    takesOk = takesOk + 1;
                    respY = yVal
                  ]
                ]
              ]
            ]
          ]
        ]
      ]
    ];
    If[status != 0, refusals = refusals + 1];
    If[extract > contrib, invOk = False];
    AppendTo[ldgLines,
      "LDG " <> ToString[cid] <> " " <> ToString[status] <> " " <> ToString[respY] <> " " <>
      ToString[ep] <> " " <> ToString[contrib] <> " " <> ToString[extract] <> " " <>
      ToString[rd64le[chain]]
    ];
  ];
  endLine = "END " <> ToString[givesOk] <> " " <> ToString[takesOk] <> " " <>
    ToString[refusals] <> " " <> ToString[contrib] <> " " <> ToString[extract];

  traceLines = Join[
    bt6Lines,
    {"BT6_ALL 729 " <> ToString[bij729] <> " " <> ToString[negSym729] <> " " <> ToString[zeroCnt] <> " " <> ToString[totPow]},
    {swarLine, hc3Line, h16Line, shaLine},
    ldgLines,
    {endLine}
  ];
  traceStr = StringRiffle[traceLines, "\n"] <> "\n";
  traceSha = Hash[StringToByteArray[traceStr], "SHA256", "HexString"];

  <|
    "bt6_states" -> 729,
    "bt6_bijection" -> (bij729 == 729),
    "bt6_neg_sym" -> (negSym729 == 729),
    "bt6_dark_zero" -> (darkZero && zeroCnt == 1),
    "bt6_torus_ok" -> torOk,
    "hc3_16_of_16" -> (hc3Ok == 16),
    "nl1_central_r3_max" -> centralR3,
    "nl1_affine_r3_max" -> affineR3,
    "h16_min_dist" -> Min[h16Dists],
    "h16_max_dist" -> Max[h16Dists],
    "h16_counts" -> {ok0, ok1, ok2, ok3, refuse4},
    "sha256_abc_hi64" -> abcHi64,
    "vmax_ceiling" -> {65536 * 1280, 2^63 - 1, 65536 * 1280 <= 2^63 - 1},
    "ovf_sym0_sum" -> ovfSym0Sum,
    "ovf_probe_overflows64" -> (Abs[(2^62) * ovfSym0Sum] > 2^63 - 1),
    "ledger_invariant_holds" -> invOk,
    "ledger_summary" -> {givesOk, takesOk, refusals, contrib, extract},
    "trace_sha256" -> traceSha,
    "trace" -> traceStr
  |>
]
