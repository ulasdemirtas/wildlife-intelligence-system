# Known Limitations

## Environmental

- Indoor laboratory validation only.
- No weatherproof enclosure.
- No outdoor winter operation.
- No solar or battery management.

## Artificial Intelligence

- Regional wildlife domain shift.
- False-positive predictions on indoor objects.
- Limited hard-negative training examples.
- Insufficient distant-object validation.
- Real-world wildlife accuracy remains unverified.

## Embedded Systems

- Limited camera resolution.
- Software JPEG encoding overhead.
- Automatic Wi-Fi reconnection not verified
  through a controlled outage test.
- No persistent offline image storage.
- Long-duration memory stability not established.

## Networking and Security

- HTTP instead of HTTPS.
- Shared API key.
- No individual camera credential lifecycle.
- No persistent idempotent upload retry.
- Camera activity monitoring instead of true heartbeat.

## Application

- Browser notifications require an active dashboard.
- The multi-camera test used two software-emulated
  camera identities and one physical camera in the system.
- Multiple physical camera deployment remains unverified.

## Reproducibility

- Model weights and raw datasets are not redistributed.
- Dataset and dependency licenses require review.
- Clean-system installation remains unverified.

## Safety

This system is an engineering prototype.

It is not a certified wildlife detection, emergency
notification or personal safety system.
