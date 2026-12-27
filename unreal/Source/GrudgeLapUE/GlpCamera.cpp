#include "GlpCamera.h"

#include "GlpSpace.h"

void FGlpCameraRig::Reset()
{
	Head = FVector3f::ZeroVector;
	bChaseSet = false;
	ChaseSway = 0.f;
	bFilmSet = false;
	JoltOffset = JoltVelocity = FVector3f::ZeroVector;
}

void FGlpCameraRig::AddJolt(const FVector3f& Push, float Speed)
{
	if (Push.SizeSquared() < 1e-6f)
	{
		return;
	}
	JoltVelocity += Push.GetSafeNormal() * FMath::Clamp(Speed * 0.06f, 0.04f, 0.9f);
}

FVector FGlpCameraRig::OverGround(const FVector& Point, double Clearance) const
{
	if (Ground)
	{
		if (const TOptional<double> Height = Ground(Point); Height.IsSet() && Point.Z < Height.GetValue() + Clearance)
		{
			return FVector(Point.X, Point.Y, Height.GetValue() + Clearance);
		}
	}
	return Point;
}

FGlpShot FGlpCameraRig::Follow(const FTransform& Car, const FVector& Velocity, float SpeedMps, const FVector2f& Acceleration, float Roughness, float DeltaSeconds)
{
	FGlpShot Shot;
	auto Local = [&Car](const FVector3f& Godot) { return Car.TransformPosition(GlpSpace::GodotLocalToUnreal(Godot.X, Godot.Y, Godot.Z)); };
	const float SpeedFactor = FMath::Clamp(SpeedMps / 60.f, 0.f, 1.f);
	// The jolt's spring, sub-stepped: one step of a 30 fps frame would overshoot.
	for (float Left = DeltaSeconds; Left > 0.f; Left -= 1.f / 120.f)
	{
		const float H = FMath::Min(Left, 1.f / 120.f);
		JoltVelocity += (-JoltOffset * 160.f - JoltVelocity * 16.f) * H;
		JoltOffset += JoltVelocity * H;
	}
	if (View == EGlpView::Cockpit)
	{
		// A touch of forward lean at speed. Road feel: a few millimetres that grow with speed and on rough ground, as
		// smooth noise at about 11 Hz (CameraRig 0.36): a fresh random offset every frame shook the whole cabin by a
		// few pixels a frame and read as trembling shadows (the owner's report of 7 November). On asphalt no more than half a millimetre (0.95): with four times that much the cabin still moved by up to
		// two pixels a frame, never twice the same way, and the upscaler could not settle on the dials' small print.
		const float Lean = SpeedFactor * 0.06f;
		const float Jitter = (0.00015f + 0.00045f * SpeedFactor + 0.008f * Roughness) * FMath::Clamp(SpeedMps / 4.f, 0.f, 1.f);
		VibrationTime += DeltaSeconds;
		const FVector3f Shake(FMath::PerlinNoise1D(VibrationTime * 11.f) * Jitter, FMath::PerlinNoise1D(VibrationTime * 11.f + 57.f) * Jitter, 0.f);
		// The head on the neck lags the car by a few centimetres and settles: the cabin seems to move around the
		// eyes the way the 1989 cabinet slid its painted dashboard (US 5,005,148).
		const FVector3f Target(FMath::Clamp(-Acceleration.X * 0.0035f, -0.045f, 0.045f), 0.f, FMath::Clamp(Acceleration.Y * 0.0028f, -0.04f, 0.03f));
		Head += (Target - Head) * FMath::Clamp(DeltaSeconds * 6.f, 0.f, 1.f);
		const FVector EyePoint = Local(Eye + Head + JoltOffset + FVector3f(0.f, 0.f, -Lean) + Shake);
		const FVector LookPoint = Local(Eye + FVector3f(Head.X * 0.5f, -CockpitDrop, -14.f));
		Shot.Location = EyePoint;
		Shot.Rotation = FRotationMatrix::MakeFromXZ(LookPoint - EyePoint, Car.GetUnitAxis(EAxis::Z)).ToQuat();
		// A little wider at speed: the eye takes in more of the road as it looks further ahead.
		Shot.HorizontalFov = GlpSpace::HorizontalFov(CockpitFov + 6.f * FMath::Clamp(SpeedMps / 75.f, 0.f, 1.f));
		return Shot;
	}
	if (View == EGlpView::Film)
	{
		return FollowFilm(Car, Velocity, SpeedMps, DeltaSeconds);
	}
	// A little further back and lower with a longer lens (0.11): at 62 degrees from 6.3 m the car was drawn in a fish-eye.
	// On the loop's wall and over its top the eye moves in towards the loop's centre with the tilt (CameraRig 0.35:
	// straight back along the car's axis it sat inside the deck for the whole climb).
	const FVector CarUp = Car.GetUnitAxis(EAxis::Z);
	const float Tilt = 1.f - FMath::Max(static_cast<float>(CarUp.Z), -1.f);
	// Nailed to the car with a lens of 54 degrees at every speed, 130 km/h looked like 50 (0.96). With speed the lens now opens by ten degrees and the eye moves in so that the car keeps its size:
	// the road's edges run faster past. It falls back a little when the car pulls and closes up when it brakes, and it is aimed into the bend, so that the car drifts to the outside of the picture
	// and shows the road it turns into. All of that ends where the car leans over in the loop.
	const float Level = FMath::Clamp(1.f - 2.f * Tilt, 0.f, 1.f);
	// By the speed over the ground, whichever way the nose points, and with a time of its own: a trunk takes the car's speed in one step, and the picture jumped by a tenth in that frame.
	const float Wide = FMath::SmoothStep(0.f, 1.f, FMath::Min(static_cast<float>(Velocity.Size()) / 6000.f, 1.f));
	ChaseOpen = bChaseSet ? ChaseOpen + (Wide - ChaseOpen) * FMath::Clamp(DeltaSeconds * 3.f, 0.f, 1.f) : Wide;
	const float Open = ChaseOpen;
	const float Pull = FMath::Clamp(Acceleration.Y * 0.05f, -0.5f, 0.3f) * Level;
	ChaseSway += (FMath::Clamp(Acceleration.X * 0.085f, -0.95f, 0.95f) * Level - ChaseSway) * FMath::Clamp(DeltaSeconds * 2.6f, 0.f, 1.f);
	const FVector Target = Local(FVector3f(0.f, 1.62f - CgHeight + 2.2f * Tilt, 6.6f - 0.95f * Open * Level + Pull));
	// Carried along with nine tenths of the car's speed first (three quarters until 0.92), as the film view's eye is: left to the spring alone it hung back a sixth of a second of travel, 5 m more at
	// 118 km/h and 9 m at 200, and the faster one drove, the smaller the car was (0.91). The tenth that is left still lets it pull away a little.
	ChaseEye = bChaseSet ? FMath::Lerp(ChaseEye + Velocity * (0.9 * DeltaSeconds), Target, FMath::Clamp(DeltaSeconds * 6.f, 0.f, 1.f)) : Target;
	const bool bWasSet = bChaseSet;
	bChaseSet = true;
	// The aim follows on a spring too, a shorter one (0.98): welded to the car, that stood in the middle of the picture without stirring by a pixel, as if it had been pasted there.
	const FVector Aim = Local(FVector3f(ChaseSway, 0.7f - CgHeight, -2.f));
	ChaseLook = bWasSet ? FMath::Lerp(ChaseLook + Velocity * DeltaSeconds, Aim, FMath::Clamp(DeltaSeconds * 9.f, 0.f, 1.f)) : Aim;
	const FVector Focus = FMath::Lerp(Aim, ChaseLook, Level);
	// The road's roughness comes through to a camera that is carried after a car: half a centimetre at speed (until 0.98 it was a millimetre), as smooth noise of some eight swings a second, more on grass.
	VibrationTime += DeltaSeconds;
	const float Tremble = (2.8f * SpeedFactor + 3.5f * Roughness * FMath::Clamp(SpeedMps / 15.f, 0.f, 1.f)) * Level;   // cm
	const FVector Shaken = Car.TransformVector(FVector(FMath::PerlinNoise1D(VibrationTime * 8.f), 0.0, 1.4 * FMath::PerlinNoise1D(VibrationTime * 8.f + 57.f)) * Tremble);
	// A knock jolts the chase eye too, two and a half times as far. Over a crest the eye stays 0.9 m over the ground
	// (CameraRig's rule), where it used to dip into the hill behind the car.
	const FVector Chase = OverGround(ChaseEye + Shaken + Car.TransformVector(GlpSpace::GodotLocalToUnreal(JoltOffset.X * 2.5, JoltOffset.Y * 2.5, JoltOffset.Z * 2.5)), 90.0);
	// The car's own up is the view's up once the road tilts past 50 degrees (the loop).
	const FVector ViewUp = CarUp.Z < 0.64 ? CarUp : FVector::UpVector;
	Shot.Location = Chase;
	// And its lens is never quite still: a pixel's tremble at speed, and a slow drift of the hand or the arm that holds it.
	const float Unrest = SpeedFactor * Level;
	const FRotator Drift(0.30f * Unrest * FMath::PerlinNoise1D(VibrationTime * 6.f + 19.f), 0.45f * Unrest * FMath::PerlinNoise1D(VibrationTime * 1.7f + 83.f), 0.35f * Unrest * FMath::PerlinNoise1D(VibrationTime * 1.1f + 131.f));
	Shot.Rotation = FRotationMatrix::MakeFromXZ(Focus - Chase, ViewUp).ToQuat() * Drift.Quaternion();
	Shot.HorizontalFov = GlpSpace::HorizontalFov(54.f + 10.f * Open * Level);
	return Shot;
}

FGlpShot FGlpCameraRig::FollowFilm(const FTransform& Car, const FVector& Velocity, float SpeedMps, float DeltaSeconds)
{
	// The film view (0.78, the owner's request of 14 November for a camera "from further away, a little like a film"):
	// a tracking shot from 17 m behind and 2.8 m up through a long lens (30 degrees upright, a 75 mm lens on 35 mm
	// film, two degrees wider at speed), which flattens the picture as a film's car chase does: the car small under
	// the middle, the road, the plain and the mountains stacked up behind it. (First tried from 15 m and 3.6 m up: it
	// looked down on the road, which filled the picture, where a film's camera car looks along it.)
	//  - It follows the car's way over the ground, not its nose, so a slide shows the car's flank as a camera car
	//    following the road would see it. The way is taken from the velocity above walking pace and kept while the car
	//    stands, flies, or hangs on the loop's wall or its top (where the way over the ground turns round).
	//  - The eye trails on a soft spring (a second to settle, the chase camera's a sixth) and so does the point it
	//    looks at: the car drifts a little in the frame under braking and in a bend instead of being nailed to it.
	//    Both are first carried along with four fifths of the car's speed: the spring alone left the eye a third of a
	//    second of travel behind its place, 10 m further back at 100 km/h and 20 m at 200, where the car was a dot.
	//    With the fifth that is left the car pulls 2 m ahead at 100 km/h and comes back under braking.
	//  - It stays 1.5 m over the ground: from this far back a crest or a cutting's bank is often in the way.
	//  - Backing out of a spin at a walk, the way is the nose's and not the velocity's: the camera does not swing
	//    round to the car's front for a few metres of reverse. A car that slides backwards at speed is still followed
	//    the way it travels, as a camera car would follow it.
	const FVector CarUp = Car.GetUnitAxis(EAxis::Z);
	FVector Way(Velocity.X, Velocity.Y, 0.0);
	const bool bLevel = CarUp.Z > 0.75;
	FVector Nose = -Car.GetUnitAxis(EAxis::Y);   // an imported car's nose is its local -Y (GlpSpace)
	Nose.Z = 0.0;
	Nose = Nose.GetSafeNormal(UE_SMALL_NUMBER, FVector::ForwardVector);
	if (!bFilmSet)
	{
		FilmWay = Nose;
	}
	if (FVector::DotProduct(Way, Nose) < 0.0 && Way.SizeSquared() < FMath::Square(800.0))
	{
		Way = -Way;
	}
	if (bLevel && Way.SizeSquared() > FMath::Square(300.0))
	{
		// Faster to turn with the car at speed, when the road ahead matters most; slow enough to ride out a twitch.
		const float Rate = FMath::Lerp(1.2f, 2.6f, FMath::Clamp(SpeedMps / 40.f, 0.f, 1.f));
		FilmWay = FMath::Lerp(FilmWay, Way.GetSafeNormal(), FMath::Clamp(DeltaSeconds * Rate, 0.f, 1.f)).GetSafeNormal(UE_SMALL_NUMBER, FilmWay);
	}
	const FVector Centre = Car.GetLocation();
	const FVector Target = Centre - FilmWay * 1700.0 + FVector(0.0, 0.0, (2.8 - CgHeight) * 100.0);
	const FVector LookAt = Centre + FilmWay * 800.0 + FVector(0.0, 0.0, (1.0 - CgHeight) * 100.0);
	if (bFilmSet)
	{
		const FVector Carried = Velocity * (0.8 * DeltaSeconds);
		FilmEye = FMath::Lerp(FilmEye + Carried, Target, FMath::Clamp(DeltaSeconds * 3.f, 0.f, 1.f));
		FilmLook = FMath::Lerp(FilmLook + Carried, LookAt, FMath::Clamp(DeltaSeconds * 5.f, 0.f, 1.f));
	}
	else
	{
		FilmEye = Target;
		FilmLook = LookAt;
		bFilmSet = true;
	}
	FGlpShot Shot;
	// A knock shakes this camera too, by the chase camera's measure.
	Shot.Location = OverGround(FilmEye + Car.TransformVector(GlpSpace::GodotLocalToUnreal(JoltOffset.X * 2.5, JoltOffset.Y * 2.5, JoltOffset.Z * 2.5)), 150.0);
	// The car that carries this camera has a road under it too: a pixel or two through the long lens, slower than the chase camera's.
	VibrationTime += DeltaSeconds;
	const float Unrest = FMath::Min(SpeedMps / 25.f, 1.f);
	const FRotator Drift(0.08f * Unrest * FMath::PerlinNoise1D(VibrationTime * 6.f + 19.f), 0.15f * Unrest * FMath::PerlinNoise1D(VibrationTime * 1.7f + 83.f), 0.12f * Unrest * FMath::PerlinNoise1D(VibrationTime * 1.1f + 131.f));
	Shot.Rotation = FRotationMatrix::MakeFromXZ(FilmLook - Shot.Location, FVector::UpVector).ToQuat() * Drift.Quaternion();
	Shot.HorizontalFov = GlpSpace::HorizontalFov(30.f + 2.f * FMath::Clamp(SpeedMps / 60.f, 0.f, 1.f));
	return Shot;
}

FGlpShot FGlpCameraRig::Replay(const FVector& SimPosition, const FVector& SimForward) const
{
	// A high crane shot that keeps the crashed car centred, like the original's "God's eye" view
	// (CameraRig.Replay): 26 m back, 16 m up and 10 m to the side, in the simulation frame.
	const FVector Back = (-SimForward).GetSafeNormal();
	const FVector Side(-Back.Z, 0.0, Back.X);
	const FVector Crane = SimPosition + Back * 26.0 + FVector(0.0, 16.0, 0.0) + Side * 10.0;
	const FVector Look = SimPosition + FVector(0.0, 0.8, 0.0);
	FGlpShot Shot;
	Shot.Location = GlpSpace::SimToUnreal(Crane);
	Shot.Rotation = FRotationMatrix::MakeFromXZ(GlpSpace::SimToUnreal(Look) - Shot.Location, FVector::UpVector).ToQuat();
	Shot.HorizontalFov = GlpSpace::HorizontalFov(50.f);
	return Shot;
}
