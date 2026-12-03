import numpy as np
from openpi import transforms
from uavflow_policy import UAVFlowInputs, UAVFlowOutputs

class CloverInputs(UAVFlowInputs):
    def __call__(self,data):
        sample=super().__call__(data)
        cam={'observation.images.front':data['observation.images.down'],
             'observation.state':data['observation.state'],'prompt':data['prompt']}
        sample['image']['left_wrist_0_rgb']=super().__call__(cam)['image']['base_0_rgb']
        sample['image_mask']['left_wrist_0_rgb']=np.True_
        return sample

def data_transforms(model):
    return transforms.Group(inputs=[CloverInputs()],outputs=[UAVFlowOutputs()])
