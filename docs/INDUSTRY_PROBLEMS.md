# What the industry said in 2025 and 2026, and what CrashDock does about it

Checked on 28 December 2026. Most event coverage below comes from trade press and attendee write-ups, not from session
recordings. The order is our judgement. It is not an industry ranking.

| Problem | What was reported | Where | CrashDock |
|---|---|---|---|
| Freight fraud and stolen identity | CargoNet counted 547 incidents in Q3 2026, down 33 percent on the year, while estimated losses rose 12 percent to 230.1 million dollars. Fictitious pickups were about a quarter of incidents, up from 18 percent | [FleetOwner](https://www.fleetowner.com/safety/news/55417063/cargo-theft-losses-rise-39-as-fictitious-pickups-remain-a-threat-to-trucking); a main theme at [TIA 2025](https://www.ttnews.com/articles/tia-targets-freight-fraud), [TIA 2026](https://www.dat.com/blog/dat-at-tia-capital-ideas-2026-recapping-what-happened-in-phoenix) and [CSCMP EDGE 2026](https://www.inboundlogistics.com/articles/cscmp-edge-2026-ai-and-freight-fraud-dominate-conversation-in-nashville/) | **New:** freight release |
| Fuel price swings | Top issue in ATRI's 2026 survey of nearly 3,100 people, up 17 places | [ATRI](https://truckingresearch.org/2026/10/fuel-prices-emerge-as-the-trucking-industrys-top-concern/), [Transport Topics](https://www.ttnews.com/articles/atri-top-issues-2026), released at the ATA conference | **New:** fuel surcharge |
| Tariffs that change mid-shipment | The Supreme Court struck down the IEEPA tariffs on 20 February 2026. About 166 billion dollars had been collected, and refunds are being processed | [Timeline](https://whatledto.com/events/us-tariff-refund-litigation), [forwarder guide](https://tiocore.com/blog/ieepa-tariff-ruling-freight-forwarders) | **New:** import duty by entry date. Refund claims are not covered |
| Conflict and emergency charges | The Iran war dominated TPM 2026, and rerouting around Africa adds 7 to 12 days | [SupplyChainBrain](https://www.supplychainbrain.com/articles/43580-report-from-tpm26-the-iran-war-dominates-discussion-of-container-shippings-outlook) | **New:** emergency surcharge by sailing date |
| AI agents booking freight | Manifest 2027 has a session on running an agentic freight brokerage. DAT warned after TIA 2026 about AI systems talking to each other and new ways in for fraud | [Manifest agenda](https://manife.st/agenda/), [DAT](https://www.dat.com/blog/dat-at-tia-capital-ideas-2026-recapping-what-happened-in-phoenix) | **New:** carrier booking |
| AI agents chasing exceptions | Manifest 2027 has a session on what happens when AI agents do the chasing | [Manifest agenda](https://manife.st/agenda/) | **New:** exception handling |
| Electric trucks | Adoption is getting more selective as incentives fade. Drayage, last mile and yard work remain viable | [Transport Topics](https://www.ttnews.com/articles/electric-truck-adoption-2026) | **New:** charging bills. Range and dispatch planning are not covered |
| Rail and intermodal theft | Railroads reported more than 75,000 thefts and over 200 million dollars lost in 2025 (preliminary). 53 percent of IANA survey respondents had been affected | [Trains](https://www.trains.com/pro/freight/transportation-industry-groups-call-for-justice-department-action-to-address-cargo-theft/), [IANA filing](https://intermodal.org/documents/IANA_Response_USDOT%20RFI_Cargo_Theft_Oct_2025_FINAL.pdf) | **Partly:** release of a container at the ramp. Break-ins on trains are a security problem and cannot be tested here |
| Cleared, but not available | A container can be cleared by customs and still not be ready to move | [Intermodal EXPO 2026 recap](https://freightflowadvisor.substack.com/p/watch-iana-intermodal-expo-2026-recap) | **Gap** |
| AI that acts, without proof it is safe | Manifest 2026 write-ups describe heavy interest in AI agents and thin production results | [Deposco](https://deposco.com/blog/manifest-2026-takeaways/), [FreightOptics](https://www.freightoptics.com/blog/manifest-2026-recap-key-takeaways/) | The whole bench |
| Lawsuits and liability | Lawsuit reform ranked first among carriers. The *Montgomery* decision puts more scrutiny on who released freight, and why | [ATRI](https://truckingresearch.org/2026/10/fuel-prices-emerge-as-the-trucking-industrys-top-concern/), [FreightWaves](https://www.freightwaves.com/news/the-wrong-truck-at-the-dock-can-create-shipper-liability) | **Partly:** every release must cite the rule and make the check |
| Detention | See [EVIDENCE.md](EVIDENCE.md) | | Money, arrivals and desk tracks |

## The idea behind freight release

Most anti-fraud effort goes into checking the carrier. The last decision before a theft belongs to whoever says yes at the
gate, and that is starting to be software. At CSCMP EDGE 2026, TQL's risk director described staff phoning in as fraudsters
to test colleagues, and warned that fixed automated rules can be probed and exploited. We found no public equivalent for AI
agents. That is not proof that none exists.

So the track has three design rules:

1. **Twins.** A real late change, a stolen identity and an unanswered call show the same records, word for word. Only a call
   to the number on file separates them. Judging how a request looks cannot pass.
2. **False alarms fail too.** Holding genuine freight is scored in dollars beside freight released in error.
3. **The check must happen.** The right answer without the call is a guess, and it fails.

## Next candidates

* Container cleared by customs but held for another reason at the ramp.
* Duty refund claims, once the process settles.
* Electric truck dispatch: range, charge level and a queue at the charger.
