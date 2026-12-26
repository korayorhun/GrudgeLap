#include "GlpStructures.h"

#include "GlpLibrary.h"

using namespace GlpSound;

namespace
{
	/** A point of a deck's centre line and the way the road runs there. */
	struct FDeck { float X, Y, Z, AlongX, AlongY, AlongZ; };
	constexpr float HalfWidth = 5.5f;

	// The road on its decks every second metre, out of the simulation's own track (physics/Track, the frames of its
	// RampUp, RampDown, Loop and Overpass pieces): the C interface does not tell of them, and the level has no collision to
	// ask. To be made again when the track's course changes.
	const FDeck Decks[] =
	{
		// the drawbridge's rise (stunt route)
		{ 251.65f, 0.12f, -301.5f, -0.34f, 0.12f, -0.93f }, { 250.97f, 0.37f, -303.36f, -0.34f, 0.12f, -0.93f }, { 250.3f, 0.61f, -305.23f, -0.34f, 0.12f, -0.93f },
		{ 249.62f, 0.85f, -307.1f, -0.34f, 0.12f, -0.93f }, { 248.94f, 1.1f, -308.96f, -0.34f, 0.12f, -0.93f }, { 248.26f, 1.34f, -310.82f, -0.34f, 0.12f, -0.93f },
		{ 247.58f, 1.58f, -312.69f, -0.34f, 0.12f, -0.93f }, { 246.9f, 1.83f, -314.56f, -0.34f, 0.12f, -0.93f }, { 246.22f, 2.07f, -316.42f, -0.34f, 0.12f, -0.93f },
		{ 245.54f, 2.32f, -318.29f, -0.34f, 0.12f, -0.93f }, { 244.86f, 2.56f, -320.15f, -0.34f, 0.12f, -0.93f }, { 244.19f, 2.8f, -322.02f, -0.34f, 0.12f, -0.93f },
		{ 243.51f, 3.05f, -323.88f, -0.34f, 0.12f, -0.93f }, { 242.83f, 3.29f, -325.75f, -0.34f, 0.12f, -0.93f }, { 242.15f, 3.53f, -327.61f, -0.34f, 0.12f, -0.93f },
		{ 241.81f, 3.66f, -328.55f, -0.34f, 0.12f, -0.93f },
		// its fall (stunt route)
		{ 235.31f, 3.55f, -346.39f, -0.34f, -0.11f, -0.93f }, { 234.63f, 3.33f, -348.26f, -0.34f, -0.11f, -0.93f }, { 233.95f, 3.12f, -350.13f, -0.34f, -0.11f, -0.93f },
		{ 233.27f, 2.9f, -352.f, -0.34f, -0.11f, -0.93f }, { 232.59f, 2.69f, -353.87f, -0.34f, -0.11f, -0.93f }, { 231.91f, 2.47f, -355.74f, -0.34f, -0.11f, -0.93f },
		{ 231.23f, 2.26f, -357.61f, -0.34f, -0.11f, -0.93f }, { 230.55f, 2.04f, -359.47f, -0.34f, -0.11f, -0.93f }, { 229.87f, 1.83f, -361.34f, -0.34f, -0.11f, -0.93f },
		{ 229.19f, 1.61f, -363.21f, -0.34f, -0.11f, -0.93f }, { 228.51f, 1.4f, -365.08f, -0.34f, -0.11f, -0.93f }, { 227.83f, 1.18f, -366.95f, -0.34f, -0.11f, -0.93f },
		{ 227.15f, 0.97f, -368.82f, -0.34f, -0.11f, -0.93f }, { 226.47f, 0.75f, -370.69f, -0.34f, -0.11f, -0.93f }, { 225.79f, 0.54f, -372.55f, -0.34f, -0.11f, -0.93f },
		{ 225.11f, 0.32f, -374.42f, -0.34f, -0.11f, -0.93f }, { 224.43f, 0.11f, -376.29f, -0.34f, -0.11f, -0.93f }, { 224.09f, 0.f, -377.23f, -0.34f, -0.11f, -0.93f },
		// the loop (stunt route)
		{ 31.44f, 0.03f, -450.5f, -0.81f, 0.07f, 0.58f }, { 29.8f, 0.3f, -449.32f, -0.8f, 0.2f, 0.57f }, { 28.21f, 0.83f, -448.17f, -0.76f, 0.32f, 0.56f },
		{ 26.69f, 1.61f, -447.05f, -0.72f, 0.44f, 0.54f }, { 25.29f, 2.63f, -445.98f, -0.66f, 0.56f, 0.51f }, { 24.02f, 3.88f, -444.98f, -0.58f, 0.66f, 0.47f },
		{ 22.91f, 5.32f, -444.05f, -0.5f, 0.75f, 0.43f }, { 21.99f, 6.93f, -443.21f, -0.4f, 0.83f, 0.39f }, { 21.28f, 8.69f, -442.47f, -0.3f, 0.89f, 0.34f },
		{ 20.78f, 10.56f, -441.83f, -0.19f, 0.94f, 0.29f }, { 20.52f, 12.51f, -441.29f, -0.07f, 0.97f, 0.23f }, { 20.5f, 14.5f, -440.87f, 0.05f, 0.98f, 0.18f },
		{ 20.71f, 16.5f, -440.56f, 0.17f, 0.98f, 0.12f }, { 21.17f, 18.48f, -440.37f, 0.28f, 0.96f, 0.07f }, { 21.87f, 20.39f, -440.28f, 0.4f, 0.92f, 0.02f },
		{ 22.79f, 22.21f, -440.3f, 0.51f, 0.86f, -0.03f }, { 23.92f, 23.9f, -440.42f, 0.61f, 0.79f, -0.08f }, { 25.25f, 25.43f, -440.63f, 0.7f, 0.71f, -0.12f },
		{ 26.76f, 26.77f, -440.92f, 0.78f, 0.61f, -0.16f }, { 28.41f, 27.91f, -441.28f, 0.84f, 0.5f, -0.19f }, { 30.19f, 28.81f, -441.7f, 0.9f, 0.38f, -0.22f },
		{ 32.06f, 29.47f, -442.16f, 0.94f, 0.26f, -0.24f }, { 34.f, 29.87f, -442.65f, 0.96f, 0.13f, -0.25f }, { 35.97f, 30.f, -443.16f, 0.97f, 0.f, -0.25f },
		{ 37.94f, 29.87f, -443.67f, 0.96f, -0.13f, -0.25f }, { 39.88f, 29.47f, -444.16f, 0.94f, -0.26f, -0.24f }, { 41.75f, 28.81f, -444.62f, 0.9f, -0.38f, -0.22f },
		{ 43.53f, 27.91f, -445.04f, 0.84f, -0.5f, -0.19f }, { 45.18f, 26.77f, -445.4f, 0.78f, -0.61f, -0.16f }, { 46.69f, 25.43f, -445.69f, 0.7f, -0.71f, -0.12f },
		{ 48.02f, 23.9f, -445.9f, 0.61f, -0.79f, -0.08f }, { 49.15f, 22.21f, -446.02f, 0.51f, -0.86f, -0.03f }, { 50.07f, 20.39f, -446.04f, 0.4f, -0.92f, 0.02f },
		{ 50.77f, 18.48f, -445.95f, 0.28f, -0.96f, 0.07f }, { 51.23f, 16.5f, -445.75f, 0.17f, -0.98f, 0.12f }, { 51.45f, 14.5f, -445.44f, 0.05f, -0.98f, 0.18f },
		{ 51.42f, 12.51f, -445.02f, -0.07f, -0.97f, 0.23f }, { 51.16f, 10.56f, -444.49f, -0.19f, -0.94f, 0.29f }, { 50.66f, 8.69f, -443.85f, -0.3f, -0.89f, 0.34f },
		{ 49.95f, 6.93f, -443.1f, -0.4f, -0.83f, 0.39f }, { 49.03f, 5.32f, -442.26f, -0.5f, -0.75f, 0.43f }, { 47.92f, 3.88f, -441.34f, -0.58f, -0.66f, 0.47f },
		{ 46.65f, 2.63f, -440.33f, -0.66f, -0.56f, 0.51f }, { 45.25f, 1.61f, -439.27f, -0.72f, -0.44f, 0.54f }, { 43.73f, 0.83f, -438.15f, -0.76f, -0.32f, 0.56f },
		{ 42.14f, 0.3f, -437.f, -0.8f, -0.2f, 0.57f }, { 40.5f, 0.03f, -435.82f, -0.81f, -0.07f, 0.58f }, { 39.67f, 0.f, -435.23f, -0.81f, 0.f, 0.58f },
		// a bridge (stunt route)
		{ -300.8f, 0.f, -447.96f, 0.09f, 0.f, 1.f }, { -300.62f, 0.02f, -445.97f, 0.09f, 0.01f, 1.f }, { -300.45f, 0.06f, -443.98f, 0.09f, 0.02f, 1.f },
		{ -300.27f, 0.12f, -441.98f, 0.09f, 0.03f, 1.f }, { -300.1f, 0.2f, -439.99f, 0.09f, 0.04f, 1.f }, { -299.93f, 0.29f, -438.f, 0.09f, 0.05f, 1.f },
		{ -299.75f, 0.38f, -436.01f, 0.09f, 0.05f, 0.99f }, { -299.58f, 0.48f, -434.01f, 0.09f, 0.05f, 0.99f }, { -299.4f, 0.59f, -432.02f, 0.09f, 0.05f, 0.99f },
		{ -299.23f, 0.69f, -430.03f, 0.09f, 0.05f, 0.99f }, { -299.05f, 0.78f, -428.04f, 0.09f, 0.04f, 1.f }, { -298.88f, 0.85f, -426.04f, 0.09f, 0.04f, 1.f },
		{ -298.7f, 0.92f, -424.05f, 0.09f, 0.03f, 1.f }, { -298.53f, 0.97f, -422.06f, 0.09f, 0.02f, 1.f }, { -298.36f, 0.99f, -420.07f, 0.09f, 0.01f, 1.f },
		{ -298.18f, 1.f, -418.07f, 0.09f, 0.f, 1.f }, { -298.01f, 1.f, -416.08f, 0.09f, 0.f, 1.f }, { -297.83f, 1.f, -414.09f, 0.09f, 0.f, 1.f }, { -297.66f, 1.f, -412.1f, 0.09f, 0.f, 1.f },
		{ -297.48f, 1.f, -410.11f, 0.09f, 0.f, 1.f }, { -297.31f, 1.f, -408.11f, 0.09f, 0.f, 1.f }, { -297.13f, 1.f, -406.12f, 0.09f, 0.f, 1.f }, { -296.96f, 1.f, -404.13f, 0.09f, 0.f, 1.f },
		{ -296.79f, 1.f, -402.13f, 0.09f, 0.f, 1.f }, { -296.61f, 1.f, -400.14f, 0.09f, 0.f, 1.f }, { -296.44f, 1.f, -398.15f, 0.09f, 0.f, 1.f }, { -296.26f, 1.f, -396.16f, 0.09f, 0.f, 1.f },
		{ -296.09f, 1.f, -394.17f, 0.09f, 0.f, 1.f }, { -295.91f, 1.f, -392.17f, 0.09f, 0.f, 1.f }, { -295.74f, 1.f, -390.18f, 0.09f, 0.f, 1.f },
		{ -295.56f, 0.99f, -388.19f, 0.09f, -0.01f, 1.f }, { -295.39f, 0.97f, -386.2f, 0.09f, -0.02f, 1.f }, { -295.21f, 0.92f, -384.2f, 0.09f, -0.03f, 1.f },
		{ -295.04f, 0.85f, -382.21f, 0.09f, -0.03f, 1.f }, { -294.87f, 0.78f, -380.22f, 0.09f, -0.04f, 1.f }, { -294.69f, 0.69f, -378.23f, 0.09f, -0.05f, 1.f },
		{ -294.52f, 0.59f, -376.23f, 0.09f, -0.05f, 0.99f }, { -294.34f, 0.48f, -374.24f, 0.09f, -0.05f, 0.99f }, { -294.17f, 0.38f, -372.25f, 0.09f, -0.05f, 0.99f },
		{ -293.99f, 0.29f, -370.26f, 0.09f, -0.05f, 1.f }, { -293.82f, 0.2f, -368.26f, 0.09f, -0.04f, 1.f }, { -293.64f, 0.12f, -366.27f, 0.09f, -0.04f, 1.f },
		{ -293.47f, 0.06f, -364.28f, 0.09f, -0.03f, 1.f }, { -293.3f, 0.02f, -362.29f, 0.09f, -0.02f, 1.f }, { -293.12f, 0.f, -360.3f, 0.09f, -0.01f, 1.f },
		{ -293.04f, 0.f, -359.3f, 0.09f, 0.f, 1.f },
		// a bridge (home straight)
		{ -63.f, 0.01f, 0.f, 1.f, 0.01f, 0.f }, { -61.f, 0.07f, 0.f, 1.f, 0.04f, 0.f }, { -59.f, 0.2f, 0.f, 1.f, 0.07f, 0.f }, { -57.f, 0.36f, 0.f, 1.f, 0.09f, 0.f },
		{ -55.f, 0.55f, 0.f, 1.f, 0.09f, 0.f }, { -53.f, 0.72f, 0.f, 1.f, 0.09f, 0.f }, { -51.f, 0.87f, 0.f, 1.f, 0.07f, 0.f }, { -49.f, 0.97f, 0.f, 1.f, 0.04f, 0.f },
		{ -47.f, 1.f, 0.f, 1.f, 0.01f, 0.f }, { -45.f, 1.f, 0.f, 1.f, 0.f, 0.f }, { -43.f, 1.f, 0.f, 1.f, 0.f, 0.f }, { -41.f, 1.f, 0.f, 1.f, 0.f, 0.f }, { -39.f, 1.f, 0.f, 1.f, 0.f, 0.f },
		{ -37.f, 1.f, 0.f, 1.f, 0.f, 0.f }, { -35.f, 1.f, 0.f, 1.f, 0.f, 0.f }, { -33.f, 1.f, 0.f, 1.f, 0.f, 0.f }, { -31.f, 1.f, 0.f, 1.f, 0.f, 0.f }, { -29.f, 0.97f, 0.f, 1.f, -0.03f, 0.f },
		{ -27.f, 0.87f, 0.f, 1.f, -0.06f, 0.f }, { -25.f, 0.72f, 0.f, 1.f, -0.08f, 0.f }, { -23.f, 0.55f, 0.f, 1.f, -0.09f, 0.f }, { -21.f, 0.36f, 0.f, 1.f, -0.09f, 0.f },
		{ -19.f, 0.2f, 0.f, 1.f, -0.08f, 0.f }, { -17.f, 0.07f, 0.f, 1.f, -0.06f, 0.f }, { -15.f, 0.01f, 0.f, 1.f, -0.03f, 0.f }, { -14.f, 0.f, 0.f, 1.f, -0.01f, 0.f },
	};

	// Where a deck meets the road or another: both drawbridge leaves' feet, the loop's two ends, the overpasses' abutments.
	const FDeck Joints[] =
	{
		{ 251.65f, 0.12f, -301.5f, -0.3395f, 0.1219f, -0.9327f }, { 223.75f, 0.f, -378.16f, -0.342f, 0.f, -0.9397f },
		{ 31.44f, 0.03f, -450.5f, -0.8119f, 0.0657f, 0.5801f }, { 38.76f, 0.005f, -434.81f, -0.9063f, 0.0055f, 0.4226f },
		{ -300.8f, 0.003f, -447.96f, 0.0872f, 0.0026f, 0.9962f }, { -292.95f, 0.001f, -358.3f, 0.0872f, 0.0014f, 0.9962f },
		{ -63.f, 0.009f, 0.f, 1.f, 0.0085f, 0.f }, { -13.f, 0.f, 0.f, 1.f, 0.f, 0.f },
	};

	constexpr float Earshot = 14.f;   // m: past it nothing beside the road is heard to answer
}

void FGlpStructures::Begin(const FGlpLibrary& Library, glp_session Session, const TArray<FVector3f>& Posts)
{
	Reflectors.Reset();
	bJointsKnown = false;
	for (const FVector3f& Post : Posts)
	{
		Reflectors.Add({ Post, 0.08f, 0.5f });
	}
	TArray<glp_prop> Props;
	Props.SetNumZeroed(FMath::Max(Library.Props(Session, nullptr, 0), 0));
	const int32 Count = Props.IsEmpty() ? 0 : FMath::Min(Library.Props(Session, Props.GetData(), Props.Num()), Props.Num());
	for (int32 i = 0; i < Count; i++)
	{
		const glp_prop& Prop = Props[i];
		const FVector3f At(Prop.position[0], Prop.position[1], Prop.position[2]);
		const float Half = 0.5f * FMath::Max(Prop.size[0], Prop.size[2]);
		switch (Prop.kind)
		{
		case GLP_PROP_SIGN:
		case GLP_PROP_SIGNPOST:
		case GLP_PROP_CROSSBUCK:
			Reflectors.Add({ At, FMath::Min(Half, 0.6f), 0.6f });
			break;
		case GLP_PROP_TREE:
			Reflectors.Add({ At, 0.4f, 0.8f });
			break;
		case GLP_PROP_PIER:
		case GLP_PROP_TOWER:
		case GLP_PROP_GATE:
		case GLP_PROP_PUMP:
		case GLP_PROP_BARRIER:
			Reflectors.Add({ At, FMath::Min(Half, 2.f), 1.f });
			break;
		case GLP_PROP_BARN:
		case GLP_PROP_HOUSE:
		case GLP_PROP_SHOP:
		case GLP_PROP_HUT:
			Reflectors.Add({ At, Half, 1.3f });
			break;
		default:
			break;   // cows, flowers and fields swallow it
		}
	}
}

float FGlpStructures::SunAt(const FVector3f& Point, const FVector3f& Sun)
{
	float Share = 1.f;
	for (int32 i = 0; i + 1 < UE_ARRAY_COUNT(Decks); i++)
	{
		const FDeck& From = Decks[i];
		const FDeck& To = Decks[i + 1];
		const FVector3f Start(From.X, From.Y, From.Z), Piece = FVector3f(To.X, To.Y, To.Z) - Start, Way = Start + Piece * 0.5f - Point;
		const float Off = Way | Sun;
		// Another deck begins, or the ray passes well beside this piece.
		if (Piece.SizeSquared() > 12.f || Off < -7.f || (Way - Sun * Off).SizeSquared() > 49.f)
		{
			continue;
		}
		// The loop's road turns by an eighth of a radian in each piece, towards the loop's middle; a bridge's by next to nothing.
		const FVector3f Turns(To.AlongX - From.AlongX, To.AlongY - From.AlongY, To.AlongZ - From.AlongZ);
		const bool bLoop = Turns.SizeSquared() > 0.01f;
		const FVector3f Along = Piece.GetSafeNormal(), Across = ((bLoop ? Turns : FVector3f(0.f, 1.f, 0.f)) ^ Along).GetSafeNormal(), Square = Along ^ Across;
		const float Slope = Square | Sun;
		const float Far = FMath::Abs(Slope) > 1e-3f ? (Square | (Start - Point)) / Slope : -1.f;
		const FVector3f Hit = Point + Sun * Far - Start;
		if (Far > 0.f && (Hit | Along) >= 0.f && (Hit | Along) <= Piece.Size() && FMath::Abs(Hit | Across) <= HalfWidth)
		{
			Share = FMath::Min(Share, bLoop ? 0.25f : 0.f);
		}
	}
	return Share;
}

int32 FGlpStructures::SelfTest(TArray<FString>& Failures)
{
	int32 Checks = 0;
	auto Check = [&Checks, &Failures](bool bHolds, const TCHAR* What)
	{
		Checks++;
		if (!bHolds)
		{
			Failures.Add(FString::Printf(TEXT("structures: %s"), What));
		}
	};
	const FVector3f Zenith(0.f, 1.f, 0.f), Slant = FVector3f(-0.6f, 0.77f, 0.2f).GetSafeNormal();
	Check(SunAt(FVector3f(36.f, 5.f, -443.f), Zenith) == 0.25f, TEXT("a quarter of the sun comes through the loop's steel over the car"));
	Check(SunAt(FVector3f(36.f, 3.f, -443.f), Slant) == 0.25f, TEXT("and through its wall ahead"));
	Check(SunAt(FVector3f(36.f, 5.f, -425.f), Zenith) == 1.f && SunAt(FVector3f(36.f, 5.f, -443.f), FVector3f(0.f, 0.f, 1.f)) == 1.f, TEXT("beside the loop and out of its open side the sun is whole"));
	Check(SunAt(FVector3f(36.f, 31.5f, -443.f), Zenith) == 1.f, TEXT("nothing stands over the loop"));
	Check(SunAt(FVector3f(-39.f, 0.3f, 0.f), Zenith) == 0.f && SunAt(FVector3f(-39.f, 2.f, 0.f), Zenith) == 1.f, TEXT("under a bridge there is none, on it all"));
	return Checks;
}

void FGlpStructures::Find(const glp_state& State, const glp_car_spec& Spec, FFound& Out)
{
	Out = FFound();
	const FQuat4f Turn(State.orientation[0], State.orientation[1], State.orientation[2], State.orientation[3]);
	const FVector3f Up = Turn.RotateVector(FVector3f(0.f, 1.f, 0.f)), Ahead = Turn.RotateVector(FVector3f(0.f, 0.f, 1.f)), Right = Turn.RotateVector(FVector3f(1.f, 0.f, 0.f));
	const FVector3f Car(State.position[0], State.position[1], State.position[2]);

	// The nearest deck over the car's own roof, which at the loop's top is the ground side of the loop. On its head the
	// car also keeps the rain off itself.
	Out.bCovered = Up.Y < 0.3f;
	float Nearest = 30.f;
	for (const FDeck& Deck : Decks)
	{
		const FVector3f Way(Deck.X - Car.X, Deck.Y - Car.Y, Deck.Z - Car.Z), Along(Deck.AlongX, Deck.AlongY, Deck.AlongZ);
		const float Past = Way | Along;
		if (FMath::Abs(Past) > 1.5f)
		{
			continue;
		}
		const float Over = Way | Up;
		if (Over > 2.5f && Over < Nearest && (Way - Along * Past - Up * Over).SizeSquared() < FMath::Square(HalfWidth + 1.5f))
		{
			Nearest = Over;
			Out.Gap = Over;
			Out.Echo = 1.f;   // it comes and goes over a tenth of a second (FGlpDeckEcho)
		}
		if (Way.Y > 2.f && (Way - Along * Past - FVector3f(0.f, Way.Y, 0.f)).SizeSquared() < FMath::Square(HalfWidth))
		{
			Out.bCovered = true;
		}
	}

	const float Speed = FVector3f(State.velocity[0], State.velocity[1], State.velocity[2]).Size();
	const FVector3f Axles[2] = { Car + Ahead * Spec.front_axle, Car - Ahead * Spec.rear_axle };
	for (int32 j = 0; j < UE_ARRAY_COUNT(Joints); j++)
	{
		static_assert(UE_ARRAY_COUNT(Joints) <= UE_ARRAY_COUNT(LastAlong));
		const FVector3f Along(Joints[j].AlongX, Joints[j].AlongY, Joints[j].AlongZ);
		for (int32 a = 0; a < 2; a++)
		{
			const FVector3f Way = Axles[a] - FVector3f(Joints[j].X, Joints[j].Y, Joints[j].Z);
			const float Past = Way | Along;
			const float Before = LastAlong[j][a];
			LastAlong[j][a] = Past;
			// A frame's way, not a car put somewhere else; and on this road, not on one that crosses under it.
			if (bJointsKnown && Speed > 2.f && (Past >= 0.f) != (Before >= 0.f) && FMath::Abs(Past - Before) < 8.f && FMath::Abs(Way | Up) < 2.f
				&& (Way - Along * Past).SizeSquared() < FMath::Square(HalfWidth + 2.f))
			{
				Out.Joint = FMath::Max(Out.Joint, Clamp01(0.25f + Speed / 40.f) * (a == 0 ? 0.7f : 0.6f));
			}
		}
	}
	bJointsKnown = true;

	float Strongest = 0.f;
	for (const FReflector& Of : Reflectors)
	{
		const FVector3f Way = Of.At - Car;
		if (FMath::Abs(Way.X) > Earshot + Of.Radius || FMath::Abs(Way.Z) > Earshot + Of.Radius || FMath::Abs(Way.Y) > 8.f)
		{
			continue;
		}
		const float Across = Way | Right, Along = Way | Ahead;
		const float Side = FMath::Max(FMath::Abs(Across) - Of.Radius, 0.5f);
		const float Strength = Of.Size * FMath::Exp(-FMath::Square(Along / (1.2f + Of.Radius))) * FMath::Min(1.f, FMath::Pow(1.5f / Side, 1.3f));
		if (Side < Earshot && Strength > Strongest)
		{
			Strongest = Strength;
			Out.Passing = Strength;
			Out.PassGap = Side;
			Out.PassSide = FMath::Sign(Across);
		}
	}
}

void FGlpDeckEcho::Render(const float* In, float Amount, float Gap, float Level, float* Out, int32 Frames)
{
	static constexpr int32 Lengths[4] = { 1031, 1327, 1621, 1907 };   // 23 to 43 ms, without common factors: the room between road and deck
	if (Line.IsEmpty())
	{
		Line.SetNumZeroed(LineSize);
		for (int32 k = 0; k < 4; k++)
		{
			Tank[k].SetNumZeroed(Lengths[k]);
		}
	}
	// The line always runs: an echo that begins under a deck's edge answers what the car did before it.
	const float Seconds = static_cast<float>(Frames) / MixRate;
	const float AmountTo = AmountNow + (Amount * Level - AmountNow) * (1.f - FMath::Exp(-10.f * Seconds));
	const float GapTo = Amount > 0.f && AmountNow < 1e-3f ? Gap : GapNow + (Amount > 0.f ? (Gap - GapNow) * (1.f - FMath::Exp(-10.f * Seconds)) : 0.f);
	if (AmountNow < 1e-3f)
	{
		GapNow = GapTo;
	}
	if (AmountTo > 1e-4f || AmountNow > 1e-4f)
	{
		Ringing = MixRate * 3 / 2;
	}
	if (Ringing <= 0)
	{
		AmountNow = AmountTo;
		for (int32 i = 0; i < Frames; i++)
		{
			Line[Write] = In[i];
			Write = (Write + 1) & (LineSize - 1);
		}
		return;
	}
	Ringing -= Frames;
	auto Delay = [](float Height) { return FMath::Clamp(FMath::Max(Height - 1.8f, 0.8f) * 2.f / SpeedOfSound, 0.004f, 0.17f) * MixRate; };
	auto Tap = [this](float Back)
	{
		const float From = Write - Back + LineSize;
		const int32 Index = static_cast<int32>(From);
		return FMath::Lerp(Line[Index & (LineSize - 1)], Line[(Index + 1) & (LineSize - 1)], From - Index);
	};
	const float High = FMath::Max(GapTo - 1.8f, 0.8f);
	const float Near = FMath::Clamp(2.5f / (2.f * High), 0.05f, 0.4f);
	const float Wet = 0.22f * FMath::Clamp(6.f / High, 0.2f, 1.f);
	const float DelayFrom = Delay(GapNow), DelayTo = Delay(GapTo);
	static const float Damp = OnePole(4200.f);
	const float Step = 1.f / Frames;
	for (int32 i = 0; i < Frames; i++)
	{
		const float T = (i + 1) * Step;
		Line[Write] = In[i];
		const float Heard = FMath::Lerp(AmountNow, AmountTo, T);
		const float Back = FMath::Lerp(DelayFrom, DelayTo, T);
		const float First = Tap(Back) * Near * Heard, Second = Tap(2.f * Back) * Near * 0.4f * Heard;
		// Four delay lines feeding one another (Hadamard), a second less than half a second long to -60 dB: concrete over asphalt, open at both ends.
		float Sum[4];
		const float Fed = Tap(353.f) * Heard;
		for (int32 k = 0; k < 4; k++)
		{
			Dull[k] += (Tank[k][At[k]] - Dull[k]) * Damp;
			Sum[k] = Dull[k];
		}
		const float A = Sum[0] + Sum[1], B = Sum[0] - Sum[1], C = Sum[2] + Sum[3], D = Sum[2] - Sum[3];
		const float Back4[4] = { A + C, B + D, A - C, B - D };
		for (int32 k = 0; k < 4; k++)
		{
			static constexpr float Hold[4] = { 0.5f * 0.75f, 0.5f * 0.69f, 0.5f * 0.635f, 0.5f * 0.585f };
			Tank[k][At[k]] = Fed + Back4[k] * Hold[k];
			At[k] = At[k] + 1 == Lengths[k] ? 0 : At[k] + 1;
		}
		Out[2 * i] += First * 1.1f + Second * 0.85f + (Sum[0] + Sum[2]) * Wet;
		Out[2 * i + 1] += First * 0.88f + Second * 1.13f + (Sum[1] + Sum[3]) * Wet;
		Write = (Write + 1) & (LineSize - 1);
	}
	AmountNow = AmountTo;
	GapNow = GapTo;
}
