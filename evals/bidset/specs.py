"""The facts behind the benchmark: eight tenders, their revisions, and what a supplier could say to each clause.

Every document in data/bids is written from these facts, so the answer key is known before any model reads it.
All companies, projects and prices are invented.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Req:
    no: str
    title: str
    text: str  # the clause in Rev 0
    ok: str  # what a compliant supplier says
    dev: str = ""  # a clear shortfall
    alt: str = ""  # compliant, but in other units or better than asked
    item: str = ""  # set when the clause can be excluded or sold as an option
    topic: tuple[str, ...] = ()  # words that must not appear when the supplier is silent


@dataclass(frozen=True)
class Amend:
    no: str
    by: int  # addendum number
    text: str  # the clause as revised
    ok: str
    dev: str = ""
    alt: str = ""
    find: str = ""  # when set, the addendum words it as "replace X with Y"
    put: str = ""


@dataclass(frozen=True)
class Package:
    id: str
    split: str
    name: str
    project: str
    scope: str
    price: int  # EUR, the size of a typical bid
    reqs: tuple[Req, ...]
    amends: tuple[Amend, ...]
    added: tuple[tuple[int, Req], ...]  # (addendum, clause)
    deleted: tuple[tuple[int, str], ...]
    suppliers: tuple[str, str, str]
    extra: dict = field(default_factory=dict)


def commercial(weeks: int, warranty: int, bond: int, ld: str, cap: int, validity: int, advance: int, ops: int,
               thing: str) -> tuple[Req, ...]:
    return (
        Req("7.1", "Bid validity", f"The tender shall remain open for acceptance for at least {validity} days from the closing date.",
            f"offer valid for {validity} days from the closing date", f"offer valid for {validity // 2} days from the closing date",
            topic=("valid",)),
        Req("7.2", "Delivery", f"The {thing} shall be delivered to site, DAP, within {weeks} weeks of the purchase order.",
            f"delivery DAP site {weeks} weeks after purchase order", f"delivery DAP site {weeks + 8} weeks after purchase order",
            alt=f"delivery DAP site {(weeks - 2) * 7} days after purchase order", topic=("deliver", "lead time")),
        Req("7.3", "Warranty", f"The warranty period shall be at least {warranty} months, starting on the date of taking-over.",
            f"warranty of {warranty} months starting at taking-over", f"warranty of {warranty} months starting at shipment from the factory",
            alt=f"warranty of {warranty + 12} months starting at taking-over", topic=("warrant", "guarantee")),
        Req("7.4", "Performance security", f"The Supplier shall provide an on-demand performance bond for {bond}% of the contract price, valid until taking-over.",
            f"on-demand performance bond for {bond}% of the contract price, valid until taking-over",
            f"on-demand performance bond for {bond // 2}% of the contract price, valid until taking-over", topic=("bond", "security")),
        Req("7.5", "Delay damages", f"Delay damages shall accrue at {ld}% of the contract price per week of delay, up to {cap}% in total.",
            f"delay damages of {ld}% per week up to {cap}% are accepted", f"delay damages are accepted at {ld}% per week up to a cap of {cap // 2}%",
            topic=("damages", "liquidated")),
        Req("7.6", "Price basis", "Prices shall be fixed and firm for the duration of the contract and not subject to any index or escalation.",
            "prices fixed and firm for the duration of the contract", "prices subject to adjustment against the LME copper index at the date of order",
            topic=("fixed", "firm", "index", "escalat")),
        Req("7.7", "Advance payment", f"The Supplier shall state the advance payment it requires, which shall not exceed {advance}% of the contract price and shall be covered by a bank guarantee.",
            f"advance payment of {advance}% against a bank guarantee", f"advance payment of {advance + 20}% against a bank guarantee",
            topic=("advance", "down payment")),
        Req("7.8", "Training", f"On-site training for {ops} of the Purchaser's operators shall be included in the price.",
            f"on-site training for {ops} operators is included in the price", item=f"on-site training for {ops} operators", topic=("training",)),
        Req("7.9", "Spare parts", "Spare parts for two years of operation, as recommended by the manufacturer, shall be included in the price.",
            "manufacturer's recommended spare parts for two years are included in the price", item="spare parts for two years of operation",
            topic=("spare",)),
    )


GEN = Package(
    "gen", "dev", "Standby diesel generator sets", "Kestrel Data Campus, Phase 1",
    "Design, manufacture, testing, delivery and commissioning of six containerised standby diesel generator sets.", 7_400_000,
    (
        Req("4.1", "Prime rating", "Each generator set shall have a prime rating of at least 2,000 kVA at an ambient temperature of 40 °C.",
            "2,000 kVA prime power per set at 40 °C ambient", "1,850 kVA prime power per set at 40 °C ambient",
            "2.0 MVA prime power per set at 104 °F ambient", topic=("kva", "mva", "prime")),
        Req("4.2", "Start and load acceptance", "Each set shall start and accept rated load within 15 seconds of a mains failure signal.",
            "start to rated load in 15 seconds from mains failure signal", "start to rated load in 25 seconds from mains failure signal",
            "start to rated load in 12 seconds from mains failure signal", topic=("mains failure", "rated load in")),
        Req("4.3", "Noise", "The sound pressure level shall not exceed 75 dB(A) at 7 m from the enclosure at full load.",
            "sound pressure 75 dB(A) at 7 m, full load", "sound pressure 82 dB(A) at 7 m, full load", "sound pressure 72 dB(A) at 7 m, full load",
            topic=("db(a)", "sound", "noise")),
        Req("4.4", "Day tank", "Each container shall house a double-walled day tank sized for at least 8 hours at full load.",
            "double-walled day tank for 8 hours at full load", "single-walled day tank for 8 hours at full load", topic=("day tank",)),
        Req("4.5", "Emissions", "Engines shall meet EU Stage II exhaust emission limits as a minimum.",
            "engines certified to EU Stage II", alt="engines certified to EU Stage V", topic=("emission", "stage ")),
        Req("4.6", "Paralleling controls", "Synchronising and load-sharing controls for all six sets shall be supplied with redundant master controllers.",
            "synchronising and load-sharing controls for six sets with redundant master controllers",
            "synchronising and load-sharing controls for six sets with a single master controller", topic=("synchronis", "load-shar", "master controller")),
        Req("4.7", "Starting batteries", "Starting batteries shall be nickel-cadmium with dual redundant chargers.",
            "nickel-cadmium starting batteries with dual redundant chargers", "lead-acid starting batteries with dual redundant chargers",
            topic=("batter", "charger")),
        Req("4.8", "Radiator", "Cooling shall be by a set-mounted radiator rated for full load without derating.",
            "set-mounted radiator, full load without derating at the specified ambient", topic=("radiator",)),
        Req("5.1", "Factory acceptance test", "A factory acceptance test of each set at full load for 4 hours shall be included and may be witnessed by the Purchaser.",
            "factory acceptance test of each set at full load for 4 hours, witnessed, included",
            "factory acceptance test of one set at full load for 4 hours, witnessed, included",
            item="witnessed factory acceptance testing", topic=("factory acceptance", "fat")),
        Req("5.2", "Site load bank test", "A site load bank test of the complete plant shall be included, with the load banks provided by the Supplier.",
            "site load bank test of the complete plant with load banks provided by us", item="the site load bank test and load bank hire", topic=("load bank",)),
        Req("5.3", "Documents", "Operating manuals shall be delivered in English and Turkish.",
            "operating manuals in English and Turkish", "operating manuals in English only", topic=("manual",)),
    ) + commercial(30, 24, 10, "0.5", 10, 120, 10, 6, "generator sets"),
    (
        Amend("4.1", 1, "Each generator set shall have a prime rating of at least 2,250 kVA at an ambient temperature of 45 °C.",
              "2,250 kVA prime power per set at 45 °C ambient", "2,100 kVA prime power per set at 45 °C ambient", "2.25 MVA prime power per set at 113 °F ambient"),
        Amend("4.4", 1, "Each container shall house a double-walled day tank sized for at least 12 hours at full load.",
              "double-walled day tank for 12 hours at full load", find="8 hours", put="12 hours"),
        Amend("4.3", 2, "The sound pressure level shall not exceed 70 dB(A) at 7 m from the enclosure at full load.",
              "sound pressure 70 dB(A) at 7 m, full load", alt="sound pressure 68 dB(A) at 7 m, full load", find="75 dB(A)", put="70 dB(A)"),
        Amend("7.2", 2, "The generator sets shall be delivered to site, DAP, within 26 weeks of the purchase order.",
              "delivery DAP site 26 weeks after purchase order", alt="delivery DAP site 168 days after purchase order"),
    ),
    ((1, Req("4.9", "Fuel polishing", "A fuel polishing system shall be provided, with a flow of at least 40 litres per minute.",
             "fuel polishing system at 40 litres per minute", "fuel polishing system at 20 litres per minute", item="the fuel polishing system", topic=("polishing",))),
     (2, Req("5.4", "Cyber security", "Controllers with a network interface shall be certified to IEC 62443-4-2, security level 2.",
             "network controllers certified to IEC 62443-4-2, security level 2", "network controllers certified to IEC 62443-4-2, security level 1", topic=("62443", "cyber"))),),
    ((1, "4.7"),),
    ("Halden Power Systems GmbH", "Marlowe Generation Ltd", "Tessara Enerji A.Ş."),
)

SWG = Package(
    "swg", "dev", "33 kV switchgear", "Kestrel Data Campus, Phase 1",
    "Supply and commissioning of two 33 kV metal-enclosed switchboards for the campus intake substation.", 3_100_000,
    (
        Req("4.1", "Rated voltage", "The switchgear shall be rated for 36 kV with a 170 kV lightning impulse withstand voltage.",
            "rated 36 kV with 170 kV lightning impulse withstand", "rated 36 kV with 145 kV lightning impulse withstand", topic=("impulse", "36 kv")),
        Req("4.2", "Short-circuit rating", "The short-time withstand current shall be at least 25 kA for 3 seconds.",
            "short-time withstand current 25 kA for 3 seconds", "short-time withstand current 25 kA for 1 second",
            "short-time withstand current 31.5 kA for 3 seconds", topic=("withstand current", "short-time")),
        Req("4.3", "Busbar current", "The main busbars shall be rated for at least 1,250 A continuous at 40 °C.",
            "main busbars 1,250 A continuous at 40 °C", "main busbars 1,000 A continuous at 40 °C", "main busbars 1.6 kA continuous at 40 °C", topic=("busbar",)),
        Req("4.4", "Internal arc", "The switchgear shall have internal arc classification IAC AFLR for 25 kA and 1 second.",
            "internal arc classification IAC AFLR 25 kA 1 s", "internal arc classification IAC AFL 25 kA 1 s", topic=("internal arc", "iac")),
        Req("4.5", "Insulation gas", "The switchgear shall use a fluorinated-gas-free insulation medium. SF6 is not accepted.",
            "insulation by dry air, free of SF6 and other fluorinated gases", "SF6 insulated gas compartments, sealed for life", topic=("sf6", "dry air", "insulat")),
        Req("4.6", "Loss of service continuity", "The design shall meet loss of service continuity category LSC2B with partition class PM.",
            "LSC2B with partition class PM", "LSC2A with partition class PM", topic=("lsc2",)),
        Req("4.7", "Circuit breakers", "Circuit breakers shall be vacuum type, withdrawable, with mechanical endurance class M2.",
            "vacuum, withdrawable circuit breakers, endurance class M2", "vacuum, withdrawable circuit breakers, endurance class M1", topic=("breaker",)),
        Req("4.8", "Protection relays", "Protection relays shall communicate using IEC 61850 Edition 2.",
            "protection relays with IEC 61850 Edition 2", "protection relays with Modbus TCP", topic=("relay", "61850")),
        Req("4.9", "Partial discharge monitoring", "Continuous partial discharge monitoring shall be provided for every panel.",
            "continuous partial discharge monitoring on every panel", item="continuous partial discharge monitoring", topic=("partial discharge",)),
        Req("5.1", "Type tests", "Type test certificates from an accredited laboratory, not older than 5 years, shall be submitted with the bid.",
            "accredited type test certificates from the last 5 years enclosed", "type test certificates dated 2016 enclosed", topic=("type test",)),
        Req("5.2", "Commissioning", "Supervision of installation and commissioning on site shall be included for at least 30 working days.",
            "supervision of installation and commissioning on site for 30 working days", "supervision of installation and commissioning on site for 15 working days",
            item="supervision of installation and commissioning", topic=("commissioning", "supervision")),
    ) + commercial(40, 36, 10, "0.5", 10, 90, 10, 8, "switchboards"),
    (
        Amend("4.2", 1, "The short-time withstand current shall be at least 31.5 kA for 3 seconds.",
              "short-time withstand current 31.5 kA for 3 seconds", find="25 kA", put="31.5 kA", alt="short-time withstand current 40 kA for 3 seconds"),
        Amend("4.4", 1, "The switchgear shall have internal arc classification IAC AFLR for 31.5 kA and 1 second.",
              "internal arc classification IAC AFLR 31.5 kA 1 s"),
        Amend("4.3", 2, "The main busbars shall be rated for at least 2,000 A continuous at 40 °C.",
              "main busbars 2,000 A continuous at 40 °C", alt="main busbars 2.5 kA continuous at 40 °C"),
        Amend("7.3", 2, "The warranty period shall be at least 60 months, starting on the date of taking-over.",
              "warranty of 60 months starting at taking-over", alt="warranty of 5 years starting at taking-over", find="36 months", put="60 months"),
    ),
    ((1, Req("4.10", "Arc flash detection", "An optical arc flash detection system shall trip within 10 milliseconds.",
             "optical arc flash detection tripping in 10 ms", "optical arc flash detection tripping in 40 ms", "optical arc flash detection tripping in 7 ms", topic=("arc flash",))),
     (2, Req("5.3", "Digital model", "A BIM model at level of development (LOD) 400 shall be provided.",
             "BIM model at LOD 400", "BIM model at LOD 300", item="the BIM model", topic=("bim", "lod"))),),
    ((2, "4.9"),),
    ("Nordhavn Switchgear AS", "Calder & Rowe Electrical", "Vestra Elektrik San. A.Ş."),
)

UPS = Package(
    "ups", "test", "Uninterruptible power supplies", "Kestrel Data Campus, Phase 1",
    "Supply, installation supervision and commissioning of twelve UPS systems with lithium-ion batteries.", 5_200_000,
    (
        Req("4.1", "Unit rating", "Each UPS shall deliver at least 1,000 kW at unity power factor and 35 °C.",
            "1,000 kW per UPS at unity power factor and 35 °C", "900 kW per UPS at unity power factor and 35 °C", "1.0 MW per UPS at unity power factor and 95 °F", topic=("unity",)),
        Req("4.2", "Efficiency", "Double-conversion efficiency shall be at least 96.5% at 50% load.",
            "96.5% double-conversion efficiency at 50% load", "95.8% double-conversion efficiency at 50% load", "97.1% double-conversion efficiency at 50% load", topic=("efficien",)),
        Req("4.3", "Autonomy", "Batteries shall provide at least 5 minutes at full load at end of life.",
            "5 minutes at full load at battery end of life", "5 minutes at full load when the batteries are new", topic=("autonomy", "minutes at full load")),
        Req("4.4", "Battery chemistry", "Batteries shall be lithium iron phosphate and tested to UL 9540A.",
            "lithium iron phosphate batteries tested to UL 9540A", "lithium nickel manganese cobalt batteries tested to UL 9540A", topic=("lithium", "9540")),
        Req("4.5", "Input distortion", "Input current total harmonic distortion shall not exceed 3% at full load.",
            "input current distortion 3% at full load", "input current distortion 5% at full load", "input current distortion 2.5% at full load", topic=("distortion", "harmonic")),
        Req("4.6", "Static bypass", "Each system shall have a centralised static bypass rated for 100% continuous load.",
            "centralised static bypass, 100% continuous", "distributed static bypass in each module", topic=("bypass",)),
        Req("4.7", "Hot-swap modules", "Power modules shall be replaceable without transferring the load to bypass.",
            "power modules replaceable without transfer to bypass", "power modules replaceable after transfer to maintenance bypass", topic=("module",)),
        Req("4.8", "Remote monitoring", "Monitoring shall be available over SNMP v3 and Modbus TCP.",
            "monitoring over SNMP v3 and Modbus TCP", "monitoring over SNMP v2c and Modbus TCP", topic=("snmp", "modbus")),
        Req("4.9", "Short-circuit withstand", "The UPS input shall withstand a prospective fault current of 65 kA.",
            "input withstand 65 kA prospective fault current", "input withstand 50 kA prospective fault current", "input withstand 100 kA prospective fault current", topic=("prospective",)),
        Req("5.1", "Witnessed test", "A witnessed factory test of the first two units, with travel for two of the Purchaser's engineers, shall be included.",
            "witnessed factory test of two units, travel for two engineers included", item="the witnessed factory test and engineers' travel", topic=("witness",)),
        Req("5.2", "Response time", "During the warranty period, a service engineer shall be on site within 4 hours of a call.",
            "service engineer on site within 4 hours during warranty", "service engineer on site by the next business day during warranty", "service engineer on site within 2 hours during warranty", topic=("engineer on site", "response")),
    ) + commercial(24, 24, 10, "1.0", 10, 120, 15, 10, "UPS systems"),
    (
        Amend("4.3", 1, "Batteries shall provide at least 7 minutes at full load at end of life.",
              "7 minutes at full load at battery end of life", find="5 minutes", put="7 minutes", alt="450 seconds at full load at battery end of life"),
        Amend("4.9", 1, "The UPS input shall withstand a prospective fault current of 100 kA.",
              "input withstand 100 kA prospective fault current"),
        Amend("4.2", 2, "Double-conversion efficiency shall be at least 97% at 50% load.",
              "97% double-conversion efficiency at 50% load", find="96.5%", put="97%", alt="97.4% double-conversion efficiency at 50% load"),
        Amend("7.5", 2, "Delay damages shall accrue at 1.0% of the contract price per week of delay, up to 15% in total.",
              "delay damages of 1.0% per week up to 15% are accepted"),
    ),
    ((1, Req("4.10", "Battery cabinet fire detection", "Each battery cabinet shall have off-gas detection wired to the building fire alarm.",
             "off-gas detection in each battery cabinet, wired to the fire alarm", item="off-gas detection in the battery cabinets", topic=("off-gas",))),
     (2, Req("5.3", "Recycling", "The Supplier shall take back the batteries at end of life at no cost to the Purchaser.",
             "battery take-back at end of life at no cost", "battery take-back at end of life at cost plus 10%", topic=("take-back", "recycl"))),),
    ((1, "4.8"),),
    ("Lindqvist Critical Power AB", "Ashdown Power Conversion", "Korvan Güç Sistemleri A.Ş."),
)

CHL = Package(
    "chl", "test", "Air-cooled chillers", "Kestrel Data Campus, Phase 1",
    "Supply and commissioning of ten air-cooled free-cooling chillers and their plant controls.", 6_300_000,
    (
        Req("4.1", "Cooling capacity", "Each chiller shall deliver at least 1,400 kW with 20 °C leaving water at 40 °C ambient.",
            "1,400 kW per chiller, 20 °C leaving water, 40 °C ambient", "1,280 kW per chiller, 20 °C leaving water, 40 °C ambient",
            "1.45 MW per chiller, 68 °F leaving water, 104 °F ambient", topic=("leaving water",)),
        Req("4.2", "Refrigerant", "The refrigerant shall have a global warming potential below 10.",
            "refrigerant R-1234ze with a global warming potential below 10", "refrigerant R-513A with a global warming potential of 573", topic=("refrigerant", "warming")),
        Req("4.3", "Free cooling", "Full free cooling shall be available at ambient temperatures of 10 °C and below.",
            "full free cooling at 10 °C ambient and below", "full free cooling at 5 °C ambient and below", "full free cooling at 12 °C ambient and below", topic=("free cooling",)),
        Req("4.4", "Fast restart", "After a power interruption, each chiller shall return to full capacity within 180 seconds.",
            "return to full capacity within 180 seconds of power restoration", "return to full capacity within 5 minutes of power restoration",
            "return to full capacity within 2 minutes of power restoration", topic=("full capacity within", "restart")),
        Req("4.5", "Sound power", "Sound power shall not exceed 96 dB(A) per chiller at full load.",
            "sound power 96 dB(A) per chiller at full load", "sound power 101 dB(A) per chiller at full load", "sound power 93 dB(A) per chiller at full load", topic=("sound", "db(a)")),
        Req("4.6", "Coil protection", "Condenser coils shall have an epoxy coating suitable for a coastal atmosphere, class C5.",
            "epoxy-coated condenser coils, corrosion class C5", "epoxy-coated condenser coils, corrosion class C3", topic=("coil", "corrosion")),
        Req("4.7", "Pumps", "Each chiller shall have two integrated pumps, one duty and one standby, with variable speed drives.",
            "two integrated variable-speed pumps, duty and standby", "one integrated variable-speed pump", topic=("pump",)),
        Req("4.8", "Dual supply", "Each chiller shall accept two independent electrical supplies through an automatic transfer switch.",
            "two independent supplies with automatic transfer switch", item="the automatic transfer switches", topic=("transfer switch", "independent suppl")),
        Req("4.9", "Controls", "Plant controls shall connect to the building management system using BACnet/IP.",
            "plant controls with BACnet/IP", "plant controls with LonWorks", topic=("bacnet", "lonworks")),
        Req("5.1", "Performance test", "A certified performance test of two chillers at design conditions shall be included.",
            "certified performance test of two chillers at design conditions", item="certified performance testing", topic=("performance test",)),
        Req("5.2", "Commissioning", "Start-up and commissioning of all ten chillers by the manufacturer shall be included.",
            "start-up and commissioning of ten chillers by the manufacturer", item="start-up and commissioning", topic=("commissioning", "start-up")),
    ) + commercial(28, 24, 10, "0.5", 10, 90, 20, 5, "chillers"),
    (
        Amend("4.1", 1, "Each chiller shall deliver at least 1,500 kW with 23 °C leaving water at 45 °C ambient.",
              "1,500 kW per chiller, 23 °C leaving water, 45 °C ambient", "1,420 kW per chiller, 23 °C leaving water, 45 °C ambient"),
        Amend("4.4", 1, "After a power interruption, each chiller shall return to full capacity within 120 seconds.",
              "return to full capacity within 120 seconds of power restoration", find="180 seconds", put="120 seconds", alt="return to full capacity within 90 seconds of power restoration"),
        Amend("4.5", 2, "Sound power shall not exceed 92 dB(A) per chiller at full load.",
              "sound power 92 dB(A) per chiller at full load", find="96 dB(A)", put="92 dB(A)", alt="sound power 90 dB(A) per chiller at full load"),
        Amend("4.3", 2, "Full free cooling shall be available at ambient temperatures of 14 °C and below.",
              "full free cooling at 14 °C ambient and below"),
    ),
    ((1, Req("4.10", "Leak detection", "Refrigerant leak detection with an alarm to the building management system shall be provided for each chiller.",
             "leak detection on each chiller with alarm to the building management system", item="refrigerant leak detection", topic=("leak",))),
     (2, Req("5.3", "Efficiency guarantee", "The Supplier shall guarantee a seasonal efficiency (SEPR) of at least 7.5, with a price reduction if it is not met.",
             "guaranteed SEPR of 7.5 with price reduction", "expected SEPR of 7.5, without guarantee", topic=("sepr", "seasonal"))),),
    ((2, "4.7"),),
    ("Brennan Thermal Systems", "Aurelia Clima S.p.A.", "Polat Soğutma Sanayi A.Ş."),
)

TRF = Package(
    "trf", "test", "154/33 kV power transformers", "Kestrel Grid Connection",
    "Design, manufacture, transport and commissioning of two 154/33 kV power transformers.", 4_800_000,
    (
        Req("4.1", "Rating", "Each transformer shall be rated for at least 80 MVA with ONAN/ONAF cooling.",
            "80 MVA per transformer, ONAN/ONAF", "75 MVA per transformer, ONAN/ONAF", "80,000 kVA per transformer, ONAN/ONAF", topic=("mva", "onan")),
        Req("4.2", "Impedance", "The short-circuit impedance shall be 12.5% with a tolerance of plus or minus 7.5% of that value.",
            "impedance 12.5%, tolerance ±7.5%", "impedance 10%, tolerance ±7.5%", topic=("impedance",)),
        Req("4.3", "No-load loss", "No-load losses shall not exceed 38 kW per transformer.",
            "no-load loss 38 kW per transformer", "no-load loss 44 kW per transformer", "no-load loss 35 kW per transformer", topic=("no-load",)),
        Req("4.4", "Load loss", "Load losses at rated power shall not exceed 290 kW per transformer.",
            "load loss at rated power 290 kW per transformer", "load loss at rated power 325 kW per transformer", "load loss at rated power 0.27 MW per transformer", topic=("load loss at",)),
        Req("4.5", "Tap changer", "An on-load tap changer with vacuum switching and a range of plus or minus 10% shall be provided.",
            "vacuum on-load tap changer, range ±10%", "oil-switching on-load tap changer, range ±10%", topic=("tap changer",)),
        Req("4.6", "Insulating fluid", "The insulating fluid shall be a natural ester.",
            "natural ester insulating fluid", "inhibited mineral oil", topic=("ester", "mineral oil", "fluid")),
        Req("4.7", "Sound level", "The sound power level shall not exceed 78 dB(A) with all fans running.",
            "sound power 78 dB(A) with all fans running", "sound power 84 dB(A) with all fans running", topic=("sound", "db(a)")),
        Req("4.8", "Online monitoring", "Online dissolved gas analysis for at least nine gases shall be provided on each transformer.",
            "online dissolved gas analysis, nine gases, on each transformer", "online dissolved gas analysis, single gas (hydrogen), on each transformer",
            item="online dissolved gas analysis", topic=("dissolved gas",)),
        Req("4.9", "Seismic design", "The design shall withstand a horizontal ground acceleration of 0.4 g.",
            "designed for 0.4 g horizontal ground acceleration", "designed for 0.3 g horizontal ground acceleration", "designed for 0.5 g horizontal ground acceleration", topic=("seismic", "ground acceleration")),
        Req("5.1", "Transport", "Transport to the foundation, including heavy-lift offloading and route survey, shall be included.",
            "transport to the foundation with heavy-lift offloading and route survey", item="heavy-lift offloading and the route survey", topic=("offload", "route survey")),
        Req("5.2", "Heat-run test", "A temperature-rise test shall be carried out on both transformers.",
            "temperature-rise test on both transformers", "temperature-rise test on one transformer", topic=("temperature-rise",)),
    ) + commercial(60, 36, 10, "0.5", 10, 120, 20, 4, "transformers"),
    (
        Amend("4.1", 1, "Each transformer shall be rated for at least 100 MVA with ONAN/ONAF cooling.",
              "100 MVA per transformer, ONAN/ONAF", find="80 MVA", put="100 MVA", alt="100,000 kVA per transformer, ONAN/ONAF"),
        Amend("4.4", 1, "Load losses at rated power shall not exceed 340 kW per transformer.",
              "load loss at rated power 340 kW per transformer", "load loss at rated power 372 kW per transformer",
              alt="load loss at rated power 325 kW per transformer"),
        Amend("4.9", 2, "The design shall withstand a horizontal ground acceleration of 0.5 g.",
              "designed for 0.5 g horizontal ground acceleration", find="0.4 g", put="0.5 g"),
        Amend("7.2", 2, "The transformers shall be delivered to site, DAP, within 52 weeks of the purchase order.",
              "delivery DAP site 52 weeks after purchase order", alt="delivery DAP site 350 days after purchase order"),
    ),
    ((1, Req("4.10", "Fire protection", "Bushings shall be of dry type with composite insulators.",
             "dry-type bushings with composite insulators", "oil-impregnated paper bushings with porcelain insulators", topic=("bushing",))),
     (2, Req("5.3", "Digital twin data", "Thermal model parameters for use in the Purchaser's digital twin shall be delivered with the test reports.",
             "thermal model parameters delivered with the test reports", item="thermal model parameters", topic=("thermal model",))),),
    ((1, "4.7"),),
    ("Ostrava Trafo a.s.", "Hallam Transformer Works", "Demirkan Trafo A.Ş."),
)

CBL = Package(
    "cbl", "test", "Medium-voltage cables", "Kestrel Grid Connection",
    "Supply, laying supervision, jointing and testing of 33 kV cable circuits, 14 km route length.", 5_900_000,
    (
        Req("4.1", "Conductor", "Cables shall be single-core with a compacted aluminium conductor of 630 mm² cross-section.",
            "single-core, compacted aluminium, 630 mm²", "single-core, compacted aluminium, 500 mm²", topic=("mm²", "conductor")),
        Req("4.2", "Insulation", "Insulation shall be water-tree-retardant XLPE rated for 90 °C continuous conductor temperature.",
            "water-tree-retardant XLPE, 90 °C continuous", "standard XLPE, 90 °C continuous", "water-tree-retardant XLPE, 194 °F continuous", topic=("xlpe", "insulation")),
        Req("4.3", "Screen", "The copper wire screen shall carry an earth fault of 25 kA for 1 second.",
            "copper wire screen for 25 kA, 1 second", "copper wire screen for 16 kA, 1 second", topic=("screen",)),
        Req("4.4", "Water blocking", "Cables shall be longitudinally and radially water-blocked.",
            "longitudinal and radial water blocking", "longitudinal water blocking", topic=("water block", "water-block", "blocking")),
        Req("4.5", "Outer sheath", "The outer sheath shall be HDPE with a semi-conductive layer for sheath testing.",
            "HDPE outer sheath with semi-conductive layer", "PVC outer sheath", topic=("sheath",)),
        Req("4.6", "Drum length", "Drum lengths shall be at least 1,000 m to limit the number of joints.",
            "drum length 1,000 m", "drum length 600 m", "drum length 1.2 km", topic=("drum",)),
        Req("4.7", "Joints and terminations", "Joints and terminations shall be of premoulded type from the cable manufacturer or a type-tested combination.",
            "premoulded joints and terminations, type-tested with this cable", "heat-shrink joints and terminations", topic=("joint", "terminat")),
        Req("4.8", "Temperature sensing", "A fibre for distributed temperature sensing shall be included in each circuit.",
            "fibre for distributed temperature sensing in each circuit", item="the temperature-sensing fibre", topic=("temperature sensing", "temperature-sensing", "fibre")),
        Req("4.9", "Fire performance", "Cables laid in buildings shall meet Euroclass Cca-s1b,d1,a1.",
            "Euroclass Cca-s1b,d1,a1 for cables in buildings", "Euroclass Eca for cables in buildings", "Euroclass B2ca-s1b,d1,a1 for cables in buildings", topic=("euroclass",)),
        Req("5.1", "After-laying test", "A VLF withstand test with partial discharge measurement shall be carried out on every circuit after laying.",
            "VLF withstand test with partial discharge measurement on every circuit", "DC withstand test on every circuit", item="after-laying tests", topic=("vlf", "after-laying", "partial discharge")),
        Req("5.2", "Laying supervision", "A laying supervisor shall be on site for the full duration of cable pulling.",
            "laying supervisor on site for the full duration of pulling", "laying supervisor on site for up to 10 days", item="laying supervision", topic=("supervis",)),
    ) + commercial(22, 24, 10, "0.5", 10, 60, 10, 3, "cables"),
    (
        Amend("4.1", 1, "Cables shall be single-core with a compacted aluminium conductor of 800 mm² cross-section.",
              "single-core, compacted aluminium, 800 mm²", find="630 mm²", put="800 mm²"),
        Amend("4.3", 1, "The copper wire screen shall carry an earth fault of 31.5 kA for 1 second.",
              "copper wire screen for 31.5 kA, 1 second"),
        Amend("4.6", 2, "Drum lengths shall be at least 1,500 m to limit the number of joints.",
              "drum length 1,500 m", find="1,000 m", put="1,500 m", alt="drum length 1.6 km"),
        Amend("7.1", 2, "The tender shall remain open for acceptance for at least 120 days from the closing date.",
              "offer valid for 120 days from the closing date", alt="offer valid for 18 weeks from the closing date"),
    ),
    ((1, Req("4.10", "Recycled content", "At least 30% of the aluminium shall be certified recycled content.",
             "30% certified recycled aluminium", "15% certified recycled aluminium", "40% certified recycled aluminium", topic=("recycled",))),
     (2, Req("5.3", "Warning tape and tiles", "Warning tape and protective tiles for the full route shall be included.",
             "warning tape and protective tiles for the full route", item="warning tape and protective tiles", topic=("warning tape", "tiles"))),),
    ((2, "4.5"),),
    ("Sorrento Cavi S.p.A.", "Pennine Cable Company", "Altay Kablo Sanayi A.Ş."),
)

FIR = Package(
    "fir", "test", "Fire detection and gas suppression", "Kestrel Data Campus, Phase 1",
    "Design, supply, installation and commissioning of fire detection and gas suppression for eight data halls.", 2_600_000,
    (
        Req("4.1", "Extinguishing agent", "The extinguishing agent shall be an inert gas mixture. Halocarbon agents are not accepted.",
            "inert gas agent IG-541", "halocarbon agent FK-5-1-12", "inert gas agent IG-55", topic=("agent", "ig-", "fk-5")),
        Req("4.2", "Discharge time", "95% of the design concentration shall be reached within 120 seconds.",
            "95% of design concentration within 120 seconds", "95% of design concentration within 180 seconds", "95% of design concentration within 1 minute", topic=("discharge", "design concentration")),
        Req("4.3", "Nozzle noise", "Discharge nozzles shall be of the silent type with a sound level not above 110 dB, to protect hard disk drives.",
            "silent nozzles, 110 dB", "standard nozzles, 125 dB", "silent nozzles, 105 dB", topic=("nozzle", " db")),
        Req("4.4", "Aspirating detection", "Very early smoke detection shall be by aspirating detectors of class A to EN 54-20.",
            "aspirating detectors, class A to EN 54-20", "aspirating detectors, class C to EN 54-20", topic=("aspirat", "54-20")),
        Req("4.5", "Detection zones", "A gas release shall require confirmation from two independent detection zones.",
            "release only on confirmation from two independent zones", "release on confirmation from one zone", topic=("zone", "confirmation")),
        Req("4.6", "Reserve cylinders", "A connected reserve bank of 100% capacity shall be provided.",
            "connected reserve bank, 100% capacity", "connected reserve bank, 50% capacity", item="the reserve cylinder bank", topic=("reserve",)),
        Req("4.7", "Pressure relief", "Pressure relief dampers with calculations shall be provided for each hall.",
            "pressure relief dampers with calculations for each hall", item="pressure relief dampers", topic=("relief",)),
        Req("4.8", "Hold time", "The design concentration shall be held for at least 10 minutes, shown by a room integrity test.",
            "10 minutes hold time, shown by room integrity test", "8 minutes hold time, shown by room integrity test", item="room integrity testing", topic=("hold time", "integrity")),
        Req("4.9", "Control panels", "Fire control panels shall be networked in a fault-tolerant loop.",
            "control panels networked in a fault-tolerant loop", "stand-alone control panels", topic=("control panel", "loop")),
        Req("5.1", "Approval", "Approval of the design by the local fire authority shall be obtained by the Supplier.",
            "design approval by the local fire authority obtained by us", item="obtaining approval from the local fire authority", topic=("authority",)),
        Req("5.2", "Maintenance", "Two maintenance visits a year shall be included during the warranty period.",
            "two maintenance visits a year during warranty", "one maintenance visit a year during warranty", "four maintenance visits a year during warranty",
            item="maintenance visits during the warranty period", topic=("maintenance visit",)),
    ) + commercial(20, 24, 5, "0.5", 10, 90, 10, 12, "systems"),
    (
        Amend("4.2", 1, "95% of the design concentration shall be reached within 60 seconds.",
              "95% of design concentration within 60 seconds", find="120 seconds", put="60 seconds"),
        Amend("4.3", 1, "Discharge nozzles shall be of the silent type with a sound level not above 100 dB, to protect hard disk drives.",
              "silent nozzles, 100 dB", alt="silent nozzles, 97 dB"),
        Amend("4.8", 2, "The design concentration shall be held for at least 20 minutes, shown by a room integrity test.",
              "20 minutes hold time, shown by room integrity test", find="10 minutes", put="20 minutes"),
        Amend("7.3", 2, "The warranty period shall be at least 36 months, starting on the date of taking-over.",
              "warranty of 36 months starting at taking-over", alt="warranty of 3 years starting at taking-over"),
    ),
    ((1, Req("4.10", "Lithium battery rooms", "The battery rooms shall have a separate water mist system.",
             "separate water mist system for the battery rooms", item="the water mist system for the battery rooms", topic=("water mist",))),
     (2, Req("5.3", "Integration test", "The Supplier shall take part in the integrated systems test of the building for at least 5 days.",
             "participation in the integrated systems test for 5 days", "participation in the integrated systems test for 2 days", topic=("integrated systems",))),),
    ((1, "4.6"),),
    ("Falkenberg Brandschutz GmbH", "Tarn Fire Engineering", "Ergun Yangın Sistemleri A.Ş."),
)

CAB = Package(
    "cab", "test", "Structured cabling and fibre backbone", "Kestrel Data Campus, Phase 1",
    "Supply, installation and testing of the campus fibre backbone and data hall cabling.", 1_900_000,
    (
        Req("4.1", "Backbone fibre", "Backbone cables shall be single-mode OS2 with at least 288 fibres per route.",
            "OS2 single-mode, 288 fibres per route", "OS2 single-mode, 144 fibres per route", "OS2 single-mode, 432 fibres per route", topic=("os2", "single-mode", "fibres per route")),
        Req("4.2", "Diverse routes", "Each building shall be served by two physically separate routes at least 20 m apart.",
            "two physically separate routes, 20 m apart", "two routes in a shared duct bank", topic=("route",)),
        Req("4.3", "Connector loss", "The insertion loss of each mated connector shall not exceed 0.35 dB.",
            "0.35 dB insertion loss per mated connector", "0.5 dB insertion loss per mated connector", "0.25 dB insertion loss per mated connector", topic=("insertion loss",)),
        Req("4.4", "Copper category", "Copper links in the data halls shall be Category 6A, shielded.",
            "Category 6A, shielded", "Category 6, unshielded", topic=("category", "copper")),
        Req("4.5", "Fire class", "All indoor cables shall meet Euroclass B2ca-s1a,d1,a1.",
            "indoor cables Euroclass B2ca-s1a,d1,a1", "indoor cables Euroclass Dca-s2,d2,a1", topic=("euroclass",)),
        Req("4.6", "Labelling", "Every cable shall be labelled at both ends with a scannable code linked to the asset database.",
            "scannable labels at both ends, linked to the asset database", "printed labels at both ends", topic=("label",)),
        Req("4.7", "Spare capacity", "Trays and ducts shall have at least 40% spare capacity at handover.",
            "40% spare capacity in trays and ducts at handover", "25% spare capacity in trays and ducts at handover", topic=("spare capacity", "tray")),
        Req("4.8", "Cabinets", "Network cabinets shall be 48U with a static load rating of 1,500 kg.",
            "48U cabinets, 1,500 kg static load", "42U cabinets, 1,000 kg static load", topic=("48u", "42u", "cabinet")),
        Req("4.9", "Locks", "Cabinet doors shall have electronic locks connected to the access control system.",
            "electronic cabinet locks connected to access control", item="electronic cabinet locks", topic=("lock",)),
        Req("5.1", "Test results", "Bidirectional OTDR and insertion loss results shall be delivered for every fibre.",
            "bidirectional OTDR and insertion loss results for every fibre", "unidirectional OTDR results for a 10% sample of fibres", topic=("otdr",)),
        Req("5.2", "System warranty", "A manufacturer's system warranty of 25 years shall be provided for the installation.",
            "manufacturer's system warranty of 25 years", "manufacturer's system warranty of 15 years", topic=("system warranty",)),
    ) + commercial(16, 24, 5, "1.0", 10, 90, 10, 4, "cabling systems"),
    (
        Amend("4.1", 1, "Backbone cables shall be single-mode OS2 with at least 576 fibres per route.",
              "OS2 single-mode, 576 fibres per route", find="288 fibres", put="576 fibres", alt="OS2 single-mode, 864 fibres per route"),
        Amend("4.3", 1, "The insertion loss of each mated connector shall not exceed 0.25 dB.",
              "0.25 dB insertion loss per mated connector", alt="0.2 dB insertion loss per mated connector"),
        Amend("4.8", 2, "Network cabinets shall be 52U with a static load rating of 1,800 kg.",
              "52U cabinets, 1,800 kg static load"),
        Amend("7.4", 2, "The Supplier shall provide an on-demand performance bond for 10% of the contract price, valid until taking-over.",
              "on-demand performance bond for 10% of the contract price, valid until taking-over", find="5%", put="10%"),
    ),
    ((1, Req("4.10", "Pre-terminated trunks", "Data hall trunks shall be factory pre-terminated with MPO-16 connectors.",
             "factory pre-terminated trunks with MPO-16 connectors", "field-spliced trunks with LC connectors", topic=("mpo", "pre-terminated", "trunk"))),
     (2, Req("5.3", "Night work", "Work in live data halls shall be carried out between 22:00 and 06:00 at no extra cost.",
             "work in live halls between 22:00 and 06:00 at no extra cost", "work in live halls between 22:00 and 06:00 at a 35% surcharge", topic=("22:00", "night"))),),
    ((2, "4.6"),),
    ("Meridian Network Infrastructure", "Castellan Fibre Ltd", "Yıldız Altyapı Çözümleri A.Ş."),
)

PACKAGES: tuple[Package, ...] = (GEN, SWG, UPS, CHL, TRF, CBL, FIR, CAB)
