from django.contrib.auth.models import User


def seed_initial_data(**kwargs) -> None:
    if not User.objects.exists():
        admin_user = User.objects.create_user(
            username="admin",
            password="admin123",
            first_name="Office Administrator",
            is_staff=True,
            is_superuser=True,
            is_active=True,
        )
        admin_user.save()

        staff_user = User.objects.create_user(
            username="staff1",
            password="staff123",
            first_name="Sales Staff",
            is_staff=False,
            is_superuser=False,
            is_active=True,
        )
        staff_user.save()

    from quotations.models import Category, Product, SiteSetting

    if not Category.objects.exists():
        cam = Category.objects.create(
            name="Camera",
            description="CCTV, IP Dome, Bullet & NVR Surveillance Systems",
            sort_order=1,
            is_active=True,
        )
        desk = Category.objects.create(
            name="Desktop",
            description="Office Workstations, Tower PCs & All-in-One Systems",
            sort_order=2,
            is_active=True,
        )
        printer = Category.objects.create(
            name="Printer",
            description="Laser, InkTank & Multifunction Office Printers",
            sort_order=3,
            is_active=True,
        )

        Product.objects.bulk_create(
            [
                Product(
                    category=cam,
                    name="4MP IP Dome Camera",
                    material="IP67 Aluminum Housing, 2.8mm Glass Lens, PoE, 30m IR Night Vision",
                    unit="pcs",
                    price=2850.00,
                    discount_percent=0.0,
                ),
                Product(
                    category=cam,
                    name="5MP Outdoor Bullet Camera",
                    material="Weatherproof Metal Body, 3.6mm HD Lens, ColorVu Sensor, Dual Bracket",
                    unit="pcs",
                    price=3650.00,
                    discount_percent=0.0,
                ),
                Product(
                    category=cam,
                    name="8-Channel 4K NVR Kit + Cabling",
                    material="Steel Chassis NVR + 2TB Surveillance HDD + 100m Pure Copper Cat6 Cable",
                    unit="set",
                    price=14500.00,
                    discount_percent=0.0,
                ),
                Product(
                    category=desk,
                    name="Office Core i5 Workstation",
                    material="ATX Steel Tower, Intel i5 13th Gen, 16GB DDR4, 512GB NVMe SSD, 500W PSU",
                    unit="unit",
                    price=34500.00,
                    discount_percent=0.0,
                ),
                Product(
                    category=desk,
                    name='Executive Core i7 Desktop + 24" Monitor',
                    material='Brushed Aluminum Case, Intel i7, 32GB DDR5, 1TB NVMe, 24" IPS FHD Display',
                    unit="set",
                    price=58900.00,
                    discount_percent=0.0,
                ),
                Product(
                    category=desk,
                    name="Compact Mini PC Reception Desk",
                    material="Anodized Aluminum Mini Chassis, Ryzen 5, 16GB RAM, 512GB SSD, VESA Mount",
                    unit="unit",
                    price=26500.00,
                    discount_percent=0.0,
                ),
                Product(
                    category=printer,
                    name="Monochrome Duplex Laser Printer",
                    material="Reinforced ABS Frame, High-Yield Drum Unit, 250-Sheet Steel Tray, USB/LAN",
                    unit="unit",
                    price=12900.00,
                    discount_percent=0.0,
                ),
                Product(
                    category=printer,
                    name="Color Multifunction InkTank Printer",
                    material="Matte Polymer Body, Integrated Refillable Ink Tank, ADF Scanner, Wi-Fi",
                    unit="unit",
                    price=16800.00,
                    discount_percent=0.0,
                ),
                Product(
                    category=printer,
                    name="A3 Heavy-Duty Office Laser MFP",
                    material="Steel-Frame Print Engine, Dual 500-Sheet Cassettes, High-Capacity Toner Kit",
                    unit="unit",
                    price=64500.00,
                    discount_percent=0.0,
                ),
            ]
        )

        SiteSetting.objects.get_or_create(
            key="default_category_id", defaults={"value": str(cam.id)}
        )

    defaults = {
        "company_name": "ROBO DIGITAL COMPUTERS",
        "company_proprietor": "P. Thangadurai M.C.A., B.Ed.",
        "company_address": "No. 54 A, Opp. Govt. Boys Hr. Sec. School, Trichy Road, Musiri - 621 211",
        "company_phone": "Cell: 81 2222 7074 | Office: 81 2222 7042 | Tel: 04326-296774",
        "company_email": "robomusiri@gmail.com",
        "company_website": "www.robodigitalcomputers.com",
        "currency_symbol": "₹",
    }
    for k, v in defaults.items():
        SiteSetting.objects.get_or_create(key=k, defaults={"value": v})
