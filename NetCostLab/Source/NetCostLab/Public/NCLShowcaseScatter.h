// P05 NetCostLab (showcase) - draws the Showcase map's scattered plants and stones as instanced meshes. Media only.

#pragma once

#include "GameFramework/Actor.h"
#include "NCLShowcaseScatter.generated.h"

class UStaticMesh;

/** One mesh and every place it stands (world transforms). */
USTRUCT(BlueprintType)
struct FNCLScatterSet
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scatter")
	TObjectPtr<UStaticMesh> Mesh;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scatter")
	TArray<FTransform> Instances;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scatter")
	bool bCastShadow = true;
};

/**
 * The scene script writes tens of thousands of flower, bush and stone placements into Sets; at BeginPlay this actor
 * makes one instanced static mesh component per set. One actor instead of thousands of placed actors keeps the map
 * small and the draw calls few (one per mesh). Nothing here replicates or ticks.
 * Command line (optional): -NCLScatterKeep=F, draw only that share (0..1] of every set (a cheaper real-time capture).
 */
UCLASS()
class ANCLShowcaseScatter : public AActor
{
	GENERATED_BODY()

public:
	ANCLShowcaseScatter();

protected:
	//~ Begin AActor
	virtual void BeginPlay() override;
	//~ End AActor

private:
	UPROPERTY(EditAnywhere, Category = "Scatter")
	TArray<FNCLScatterSet> Sets;
};
