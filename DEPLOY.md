# Deploy record — StrandedProof (Studionet, chain 61999)

- Contract: 0x42bD9ab138a0a439898CFE75EC8640d745A90331
- Explorer: https://explorer-studio.genlayer.com/address/0x42bD9ab138a0a439898CFE75EC8640d745A90331
- Deploy tx: 0x84cec561b72d832499553aa8ad5ec83f184051dd3c8848e751d85947ae820c74
- Register tx: 0xc5352b3ffa0cbdba9ab387c78f7e9609e2dccaebf0242b679cd999c8c6a69e68
- Verify tx: 0x215b1e8204743d5e6893ed75f3737916ad3b346191992c7b444e464eef2033e1
- Case 0 read back: status attested, verdict stranded, is_stranded true.
  Found figures micro: balance 44416, settled 0, gate 425000,
  cheapest session 460000. Evidence: https://faucet.flop.network/limits
  and https://github.com/flop-labs/network/issues/3674
- First deploy 0x606D9E8969C25231313b9E64100eDdF0543eF1B9 returned
  unverifiable (extractor set found=0 despite exact figures); prompt
  clarified and redeployed as the address above. Honest record kept.

## v2 identity-binding redeploy — 17 Dec 2026 (steward rejection fix)
- Contract: 0x899c60eac59A6CDF2B5736e9b6fB647EC5A01137
- Explorer: https://explorer-studio.genlayer.com/address/0x899c60eac59A6CDF2B5736e9b6fB647EC5A01137
- Deploy tx: 0x96742fe11901c60d967671a78add4a6e7242c5b2371d55ad85fc7672ef0fb8ee
- Register tx: 0xdf98e00c77479f257c9b1b49935d18fc0d4867fe492fa141242707447bc9e46f
- Verify tx (first, finalized but case stayed registered): 0xa72653acdd9235d474f1e53a13b9fd67999dc7aaa865f6b9ecaa9fd0eafa7d70
- Verify tx (second, attested): 0x5e84a9e840f06dcc4732f748a484967a120f5ad08ece576dbabb94a6147eb4af
- Case 0 read back: status attested, verdict stranded, is_stranded true,
  reasons "Verdict stranded. Identity match 1. Balance micro 44416,
  settled micro 0, gate micro 425000, cheapest session micro 460000."
  limits_host faucet.flop.network, account_host github.com.
- Tests: 17 passed. Portal resubmit NOT yet submitted; preview pending user yes.

## v3 URL-authority redeploy — 20 Dec 2026 (steward rejection fix)
- Contract: 0x7d7A680eBfed33Af920ce52B9e297fb9BCd71707
- Explorer: https://explorer-studio.genlayer.com/address/0x7d7A680eBfed33Af920ce52B9e297fb9BCd71707
- Fix: host lock parses the URL authority before stripping userinfo or
  ports and compares the normalized hostname; query/fragment/path text
  can no longer shift the compared host. Registration guard hardened
  the same way (localhost/IP/.local disguises, bracketed IP literals,
  percent-encoded authorities, backslash URLs rejected).
- Tests: 28 passed (17 pre-existing, 11 new spoof/normalization cases).
- Case 0 read back: status attested, verdict stranded, identity match 1.
  Figures micro: balance 44416, settled 0, gate 425000, cheapest
  session 460000. limits_host faucet.flop.network, account_host
  github.com.
- Deploy/register/verify tx hashes for v3 were not captured in the
  local record; the contract address above is the evidence anchor.
