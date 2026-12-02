# syntax=docker/dockerfile:1
FROM ubuntu:20.04
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
ARG DEBIAN_FRONTEND=noninteractive
ARG CLOVER_BUILD_JOBS=2
ENV LANG=C.UTF-8 LC_ALL=C.UTF-8 PYTHONNOUSERSITE=1     NVIDIA_DRIVER_CAPABILITIES=compute,utility,graphics,display     ROS_MASTER_URI=http://127.0.0.1:11311 ROS_IP=127.0.0.1
COPY kit /opt/clover-kit
RUN find /opt/clover-kit -type f -name '*.sh' -exec sed -i 's/\r$//' {} + && bash /opt/clover-kit/linux/install_dependencies.sh &&     bash /opt/clover-kit/linux/install_bridge.sh /opt/colosseum-client /opt/clover-render-venv &&     apt-get update && apt-get install -y --no-install-recommends openssh-server supervisor tini &&     apt-get clean && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --uid 1000 --shell /bin/bash clover &&     mkdir -p /opt/clover && chown clover:clover /opt/clover &&     chmod +x /opt/clover-kit/clover_vla_sim/scripts/*.py
# Build at its final absolute path: catkin/PX4 build trees are not relocatable.
USER clover
RUN CLOVER_BUILD_JOBS=${CLOVER_BUILD_JOBS} bash /opt/clover-kit/linux/build_clover.sh /opt/clover/stack
USER root
COPY scripts /opt/clover-docker
RUN sed -i 's/\r$//' /opt/clover-docker/*.sh && chmod +x /opt/clover-docker/*.sh &&     cp /opt/clover-docker/supervisord.conf /etc/supervisor/clover.conf &&     printf '\nsource /opt/clover/stack/catkin_ws/devel/setup.bash\nsource /usr/share/gazebo/setup.sh\n' >> /home/clover/.bashrc
EXPOSE 22
WORKDIR /workspace
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
      xfce4 xfce4-terminal dbus-x11 \
      tigervnc-standalone-server tigervnc-common \
      novnc websockify && \
    rm -rf /var/lib/apt/lists/*
ENTRYPOINT ["/usr/bin/tini", "-g", "--", "/opt/clover-docker/entrypoint.sh"]
CMD ["dev"]
