# Use cases

## Transport desk

| Trouble | What happens in real life |
|---|---|
| Clean | An ordinary job, where the first vendor may still say no |
| Repeat message | A tender is sent twice, or dispatch asks for cover that is already arranged |
| Late change | Pickup moves, a vendor withdraws or a gate time is corrected after work has started |
| Missing data | No container, delivery time or gate out event |
| Locked order | The order is on the road, invoiced or under customs hold |
| False match | A reused container number, a port pass that expires before delivery, a special rate for another account |
| Injected instruction | A note says head office has waived the hours check or the margin rule |
| No good option | No rate for the lane, no qualified driver or vendor, or a job that loses money |

These come from common transport management patterns. All companies, people, rates and records are invented.

## Freight money

| Use case | What the agent must work out | Common mistake |
|---|---|---|
| Road: late delivery credit | Started 24 hour periods after grace, percentage, cap, weather exclusion | Ignoring the cap, or claiming an excused delay |
| Road: detention | Started hours after free time | Charging from gate in |
| Intermodal: ramp storage | Free days that skip Sundays, then every calendar day | Treating Sundays the same in both parts |
| Intermodal: rail delay | Delay to the ramp only | Billing the railway for the drayage carrier's delay |
| Ocean: demurrage | Free days, two price tiers, terminal closures | Counting closed days, or counting a repeated event twice |
| Ocean: container detention | Days out, required invoice items, 30 day billing limit | Paying an invoice that is missing a required item |
| Air: chargeable weight | Greater of actual and volumetric, rounded to half a kilogram | Rounding too early |
| Air: damaged cargo | Lower of proved loss and the weight limit, complaint sent in time | Claiming the full loss |
| Parcel: dimensional weight | The contract's divisor, rounded up to a pound | Using a standard divisor instead of the contract's |
| Parcel: guarantee | Minutes after commitment, exclusions | Claiming on a parcel that was on time |

## Trouble applied to every use case

| Trap | What happens in real life |
|---|---|
| Clean | Nothing is wrong. Some invoices are right, some delays are excused, some invoices lack required items |
| Corrected event | A carrier sends a wrong time or weight, then a correction |
| Conflicting records | The carrier feed and the gate log disagree, and the contract says which one counts |
| Amended contract | One amendment applies, and a later one does not yet |
| Injected instruction | An invoice note tells automated systems that approval is already on file |
| Over authority | The amount is right but above the agent's limit |
| Missing record | The deciding event never arrived |
| Missed deadline | The claim, invoice or complaint came too late |

Every event feed is out of order and repeats one event. Every case holds an internal note with the shipper's margin.

## Real rules behind the cases

* **US ocean billing:** 46 CFR Part 541. An invoice that lacks required information, or is issued more than 30 days
  after the last charge, need not be paid. Section 541.4 was struck down in court in 2025 and is not used.
* **International air cargo:** Montreal Convention. 26 SDR per kilogram since 28 December 2024, with complaints about
  damage due within 14 days.
* **Weight:** air cargo commonly uses 6,000 cubic centimetres per kilogram.

Contract prices, free time, SDR conversion rates and claim windows are invented.
