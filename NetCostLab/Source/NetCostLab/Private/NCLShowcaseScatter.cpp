// P05 NetCostLab (showcase) - ANCLShowcaseScatter.

#include "NCLShowcaseScatter.h"

#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "NCLLog.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(NCLShowcaseScatter)

ANCLShowcaseScatter::ANCLShowcaseScatter()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	bReplicates = false;
}

void ANCLShowcaseScatter::BeginPlay()
{
	Super::BeginPlay();
	if (GetNetMode() == NM_DedicatedServer)
	{
		return;     // nothing to draw
	}
	// -NCLScatterKeep=F (0..1] keeps that share of every set (the real-time capture lowers its render cost with it); the
	// choice is a fixed function of the instance's index, so every run with the same value draws the same instances.
	float Keep = 1.0f;
	FParse::Value(FCommandLine::Get(), TEXT("NCLScatterKeep="), Keep);
	Keep = FMath::Clamp(Keep, 0.01f, 1.0f);
	int32 Total = 0;
	for (const FNCLScatterSet& Set : Sets)
	{
		if (!Set.Mesh || Set.Instances.IsEmpty())
		{
			continue;
		}
		TArray<FTransform> Kept;
		Kept.Reserve(Set.Instances.Num());
		for (int32 Index = 0; Index < Set.Instances.Num(); ++Index)
		{
			if (Keep >= 1.0f || (HashCombine(GetTypeHash(Index), 0x9E3779B9u) % 1000u) < static_cast<uint32>(Keep * 1000.0f))
			{
				Kept.Add(Set.Instances[Index]);
			}
		}
		UInstancedStaticMeshComponent* Component = NewObject<UInstancedStaticMeshComponent>(this);
		Component->SetStaticMesh(Set.Mesh);
		Component->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Component->SetCastShadow(Set.bCastShadow);
		// A thinned set is a real-time recording: with every plant in it, the global distance field costs 5 ms of GPU time a
		// frame as the camera moves. The ground and the hills carry the bounce light, so the recording leaves the plants out.
		Component->bAffectDistanceFieldLighting = Keep >= 1.0f;
		Component->SetupAttachment(RootComponent);
		Component->RegisterComponent();
		Component->AddInstances(Kept, false, true);
		Total += Kept.Num();
	}
	UE_LOG(LogNetCostLab, Display, TEXT("NCL showcase: %d scatter sets, %d instances (keep %.2f)"), Sets.Num(), Total, Keep);
}
